import logging
from threading import Lock

from langchain_community.tools.google_serper.tool import GoogleSerperResults
from langchain_community.utilities import GoogleSerperAPIWrapper
from langchain_core.tools import StructuredTool

from microservices.shared.config import SERPER_API_KEY

if not SERPER_API_KEY:
    raise ValueError("Set the SERPER_API_KEY environment variable.")

logger = logging.getLogger(__name__)

MAX_SEARCHES = 10


def get_search_tool():
    serper = GoogleSerperResults(api_wrapper=GoogleSerperAPIWrapper())

    # A new counter and lock for every research request.
    search_counter = {"count": 0}
    counter_lock = Lock()

    def limited_search(query: str) -> str:
        with counter_lock:
            if search_counter["count"] >= MAX_SEARCHES:
                logger.warning(
                    "Search limit reached (%s/%s); skipping query=%r",
                    search_counter["count"],
                    MAX_SEARCHES,
                    query,
                )
                return (
                    f"Search limit reached. You have already used "
                    f"all {MAX_SEARCHES} searches. Continue your "
                    "research using the information already collected."
                )

            search_counter["count"] += 1
            current_count = search_counter["count"]

        logger.info("Search %s/%s query=%r", current_count, MAX_SEARCHES, query)

        return serper.invoke({"query": query})

    search_tool = StructuredTool.from_function(
        func=limited_search,
        name="google_serper_search",
        description=(
            "Search the web using Google Serper. "
            "Provide one search query at a time."
        ),
    )

    return search_tool, search_counter
