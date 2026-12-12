# Financial Researcher

Financial Researcher creates a sourced financial research dossier, writes a
Markdown analysis report, and audits the report against the research. The
project is a hands-on way to become familiar with LangGraph workflows,
Docker, and Kubernetes deployments. The repository contains two ways to run
the application:

- **Monolith**: researcher, analyst, and auditor run in one application.
- **Microservices**: researcher, analyst, auditor, and orchestrator run as
  separate services.

Both stacks expose the same research endpoint on port `8000`; run only one at
a time unless you change a host port mapping.

## Workflow and structure

The LangGraph workflow passes research through three stages:

1. **Researcher** gathers a sourced research dossier for the company and
   requested period.
2. **Analyst** turns the dossier into a Markdown report and saves it to the
   reports directory.
3. **Auditor** reads the saved report, compares it with the original dossier,
   and returns a pass/fail result with feedback.

After the audit, the graph ends if the report passes or the revision limit has
been reached. Otherwise it sends the auditor's feedback back to the Analyst,
then audits the revised report:

```mermaid
flowchart LR
    Start --> Researcher --> Analyst --> Auditor
    Auditor -->|Pass or revision limit reached| End
    Auditor -->|Fail and revisions remain| Analyst
```

### Microservices state updates

The orchestrator initializes state from the request with the company name,
ticker, and research period. It also initializes empty research findings,
report filename, and audit feedback, sets `audit_passed` to `false`, and sets
`revision_count` to `0`. The state fields are defined in
[FinancialResearchState](microservices/orchestrator/state.py).

Each graph node returns only the fields it changes. LangGraph merges those
partial updates into the current state; fields omitted by a node keep their
previous values:

- **Researcher** sets `research_findings`.
- **Analyst** sets `report_filename`. If it received audit feedback, the
  orchestrator increments `revision_count`.
- **Auditor** sets `audit_passed` and `audit_feedback`.

The graph then ends if the audit passed or the revision limit was reached.
Otherwise it routes directly back to Analyst. The report itself is saved to
the shared reports directory; the orchestrator state keeps its filename, not
the full report content. The `/research` response includes the audit outcome,
feedback, report filename, and revision count.

In the monolith, these nodes run in one application process and share the MCP
file tools. In the microservices setup, the orchestrator runs the graph and
calls the Researcher, Analyst, and Auditor APIs over HTTP. See the monolith
[graph](app/workflow/graph.py) and the [microservices graph](microservices/orchestrator/graph.py).

## Requirements

- Docker Engine with Docker Compose v2 (container execution)
- Python 3.14 and pip (local execution)
- Node.js 24+ with npm (required by the MCP filesystem tools)
- A DeepSeek API key
- A Serper API key

## Configuration

Create `.env` from `.env.example` if you do not already have one. Set
`DEEPSEEK_API_KEY` and `SERPER_API_KEY`; the LangSmith variables are optional.
Run commands from the repository root so the application can load `.env`.

Reports are written to `reports/` relative to the application's working
directory: the repository's `reports/` directory for local runs and
`/app/reports` in containers. Set `REPORTS_HOST_DIR` to choose which host
directory is mounted at `/app/reports`. Its default, `../reports`, resolves
to the repository's `reports/` directory from either Compose file.

## Container execution

Run one stack at a time; both publish port `8000`.

### Monolith

From the repository root:

```bash
docker compose -f app/docker-compose.yaml up --build
```

The API is available at `http://localhost:8000`. Reports are persisted in the
directory configured by `REPORTS_HOST_DIR` (default: `reports/`).

### Microservices

From the repository root:

```bash
docker compose -f microservices/docker-compose.yaml up --build
```

The orchestrator is available at `http://localhost:8000`. It calls the
researcher, analyst, and auditor services over the Compose network. Reports
are persisted in the directory configured by `REPORTS_HOST_DIR` (default:
`reports/`).

Stop either stack with `Ctrl+C`, or run the corresponding command with
`down`:

```bash
docker compose -f app/docker-compose.yaml down
docker compose -f microservices/docker-compose.yaml down
```

## Local execution (without containers)

Run commands from the repository root. Create and activate a virtual
environment for the stack you want to run.

### Monolith

```bash
python3.14 -m venv .venv-monolith
source .venv-monolith/bin/activate
python -m pip install -r app/requirements.txt
python -m app.main
```

The monolith API is available at `http://localhost:8000`. Reports are written
to `reports/` in the repository.

### Microservices

Install the requirements for all four services into one virtual environment:

```bash
python3.14 -m venv .venv-microservices
source .venv-microservices/bin/activate
python -m pip install \
  -r microservices/researcher/requirements.txt \
  -r microservices/analyst/requirements.txt \
  -r microservices/auditor/requirements.txt \
  -r microservices/orchestrator/requirements.txt
```

Start each service in a separate terminal, from the repository root, with the
microservices virtual environment activated:

```bash
uvicorn microservices.researcher.api:app --host 0.0.0.0 --port 8001
uvicorn microservices.analyst.api:app --host 0.0.0.0 --port 8002
uvicorn microservices.auditor.api:app --host 0.0.0.0 --port 8003
uvicorn microservices.orchestrator.api:app --host 0.0.0.0 --port 8000
```

The orchestrator uses these local service URLs by default. Override
`RESEARCHER_URL`, `ANALYST_URL`, or `AUDITOR_URL` if you use different ports.
The API is available at `http://localhost:8000`.

## API

Both stacks provide `GET /health` and `POST /research`. Interactive API
documentation is available at `http://localhost:8000/docs` while a stack is
running.

Example request:

```bash
curl -X POST http://localhost:8000/research \
  -H 'Content-Type: application/json' \
  -d '{
    "company_name": "Example Corporation",
    "ticker": "EXM",
    "research_period": "2022-2025"
  }'
```

`company_name` is required. `ticker` and `research_period` have defaults.
The response includes the audit outcome and report filename.

## Kubernetes (monolith)

The manifest at `k8s/financial-research.yaml` deploys the monolith and creates
a namespace and persistent volume claim. Before applying it:

1. Build `financial-researcher:local` and make that image available to your
   Kubernetes cluster:

   ```bash
   docker build -f app/Dockerfile -t financial-researcher:local .
   ```

2. Create the namespace and a `financial-research-secrets` Secret from `.env`:

   ```bash
   kubectl create namespace financial-research \
     --dry-run=client -o yaml | kubectl apply -f -
   kubectl create secret generic financial-research-secrets \
     --namespace financial-research \
     --from-env-file=.env
   ```

3. Apply the manifest:

   ```bash
   kubectl apply -f k8s/financial-research.yaml
   ```

The manifest expects the image to be available to the cluster; for local
clusters, use the cluster's documented image-loading workflow.

## Kubernetes (microservices)

The manifests in `k8s-microservices/` deploy the Researcher, Analyst, Auditor,
and Orchestrator as separate services. Build the images from the repository
root and make them available to your Kubernetes cluster:

```bash
docker build -f microservices/researcher/Dockerfile -t researcher:latest .
docker build -f microservices/analyst/Dockerfile -t analyst:latest .
docker build -f microservices/auditor/Dockerfile -t auditor:latest .
docker build -f microservices/orchestrator/Dockerfile -t orchestrator:latest .
```

For local clusters, use the cluster's documented image-loading workflow. Then
create the namespace, application Secret from `.env`, and reports volume:

```bash
kubectl apply -f k8s-microservices/namespace/namespace.yaml
kubectl create secret generic financial-research-secrets \
  --namespace financial-research \
  --from-env-file=.env \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s-microservices/storage/reports-pvc.yaml
```

Apply the service and deployment manifests:

```bash
kubectl apply --recursive \
  -f k8s-microservices/services/ \
  -f k8s-microservices/deployments/
```

The reports PVC uses the `standard` StorageClass; update
`k8s-microservices/storage/reports-pvc.yaml` if your cluster uses a different
StorageClass. The orchestrator calls the other services by their in-cluster
service names. Its Service is a `ClusterIP`; the Minikube section below shows
how to access it locally.

## Local Kubernetes cluster with Minikube

Minikube is an option for running either Kubernetes stack locally. Install
[Minikube](https://minikube.sigs.k8s.io/docs/start/) and Docker, then start a
cluster:

```bash
minikube start --driver=docker
```

After building the image or images for the stack you want to run, load them
into Minikube so Kubernetes can use them:

```bash
# Monolith
minikube image load financial-researcher:local

# Microservices
minikube image load researcher:latest
minikube image load analyst:latest
minikube image load auditor:latest
minikube image load orchestrator:latest
```

Then follow the corresponding Kubernetes deployment steps above. The
manifests use `imagePullPolicy: IfNotPresent`, so the locally loaded images
can be used without pushing them to a registry.

Both applications use `ClusterIP` Services, which are reachable inside the
cluster. To access one locally, run the matching port-forward command:

```bash
# Monolith
kubectl port-forward -n financial-research service/financial-researcher 8000:8000

# Microservices (Orchestrator API)
kubectl port-forward -n financial-research service/orchestrator 8000:8000
```

Run only the command for the stack you deployed and keep it running. In
another terminal, check the API's health and submit a research request:

```bash
curl http://localhost:8000/health

curl -X POST http://localhost:8000/research \
  -H 'Content-Type: application/json' \
  -d '{
    "company_name": "Example Corporation",
    "ticker": "EXM",
    "research_period": "2022-2025"
  }'
```
