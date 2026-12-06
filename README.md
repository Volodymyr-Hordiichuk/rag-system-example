# Music RAG (simple version) – SaSW Task 2

> Full explanation of every file, function and concept: [GUIDE.md](GUIDE.md)

A web app that answers questions about music. It uses **11 PDF articles** and the **Task 1 ontology**,
and it runs fully on your own machine.

## Run
```
docker compose up --build
```
Open **http://127.0.0.1:5000** (`localhost` may hit a Windows/WSL relay). On the first start the app downloads the models (~3 GB, skipped if the
big "Task 2" project already downloaded them) and indexes the PDFs (about 1 minute).
Stop with `docker compose down`.

## How it works
```
browser ─► app (Flask + rag.py) ─┬─► rdflib: ontology facts via SPARQL (OWL-RL reasoning)
                                 ├─► ollama: bge-m3 turns the question into a vector
                                 ├─► qdrant: finds the 5 most similar PDF chunks
                                 └─► ollama: qwen2.5:3b writes the answer from facts + chunks
```
The **🔬 Under the hood** page shows each step of the last question, with the JSON sent to and
received from each container and the time each step took.

## Technologies
| Part | Used |
|---|---|
| web app | Flask (Python) API + one HTML page, CSS, and TypeScript (compiled by the Docker build) |
| language model | Qwen 2.5 3B, run by Ollama |
| embeddings (text → vector) | BGE-M3 (1024 numbers), run by Ollama |
| vector database | Qdrant |
| ontology | rdflib (SPARQL) + owlrl (OWL 2 RL reasoner), file `data/ontology.owl` |
| PDF text | PyMuPDF |
| deployment | Docker Compose, 3 containers: app, ollama, qdrant |

## Files
- `rag.py`: all the logic (ontology, indexing, question answering)
- `app.py`: Flask: `/` serves the page, `POST /api/ask` returns the answer and trace as JSON
- `templates/index.html`: page layout
- `static/app.ts`: browser logic (send question, show answer, sources, trace); `static/style.css`: design
- `data/`: the PDFs and the ontology

## Documents (`data/pdfs`)
| File | Source |
|---|---|
| michael_jackson_thriller_library_of_congress | Library of Congress, National Recording Registry essay (J. Vogel) |
| michael_jackson_death_wsws_2009, …_tragedy_wsws_2003 | World Socialist Web Site articles (D. Walsh) |
| nirvana_nevermind_library_of_congress | Library of Congress, National Recording Registry essay (J. Shepperd) |
| nirvana_nevermind_reissue_wsws_2012 | World Socialist Web Site (N. Barrickman) |
| queen_freddie_mercury_the_conversation_2021 | The Conversation (L. Carriage), CC BY-ND 4.0, converted to PDF |
| kendrick_lamar_damn_music_research_forum_2021 | Music Research Forum journal, Univ. of Cincinnati (M. Pflanzen) |
| kendrick_lamar_pulitzer_wsws_2018 | World Socialist Web Site (H. Lee) |
| daft_punk_random_access_memories_wsws_2013 | World Socialist Web Site (Z. Corrigan) |
| us_music_industry_riaa_2023, …_2024 | RIAA year-end US music revenue reports |
