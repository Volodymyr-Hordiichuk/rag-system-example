import glob
import os
import re
import time

import owlrl
import pymupdf
import requests
from rdflib import OWL, RDF, BNode, Graph

OLLAMA = os.getenv("OLLAMA_URL", "http://localhost:11434")
QDRANT = os.getenv("QDRANT_URL", "http://localhost:6333")
CHAT_MODEL, EMBED_MODEL = "qwen2.5:3b", "bge-m3"
COLLECTION, TOP_K = "music", 5
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
NS = "http://www.semanticweb.org/student/ontologies/2025/music-streaming#"

# ---------------------------------------------------------------- ontology (knowledge graph)
graph = Graph().parse(f"{DATA}/ontology.owl", format="xml")
asserted = set(graph)                                             # facts written in Protégé
owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(graph)       # + facts inferred by the reasoner


def name(node):
    return str(node).split("#")[-1].replace("_", " ")


ENTITIES = {name(s).lower(): s for s in graph.subjects(RDF.type, OWL.NamedIndividual) if str(s).startswith(NS)}


def ontology_facts(question):
    q = " " + re.sub(r"[^\w]+", " ", question.lower().replace("'", "")) + " "
    found = [iri for label, iri in ENTITIES.items() if f" {label} " in q and len(label) > 2]
    facts, queries = [], []
    for iri in found:
        query = f"""SELECT ?s ?p ?o WHERE {{
  {{ <{iri}> ?p ?o . BIND(<{iri}> AS ?s) }} UNION
  {{ ?s ?p <{iri}> . BIND(<{iri}> AS ?o) }} UNION
  {{ <{iri}> ?link ?s . ?s ?p ?o . FILTER(?link != rdf:type) }} }}"""
        queries.append(query)
        for s, p, o in graph.query(query):
            own = str(p).startswith(NS) or (p == RDF.type and str(o).startswith(NS))
            if not own or isinstance(o, BNode):
                continue
            pred = "is a" if p == RDF.type else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name(p)).lower()
            fact = f"{name(s)} {pred} {name(o)}" + ("" if (s, p, o) in asserted else " (inferred)")
            if fact not in facts:
                facts.append(fact)
    return {"entities": [name(e) for e in found], "sparql": queries, "facts": facts[:50]}


# ---------------------------------------------------------------- indexing (runs once)
def embed(texts):
    r = requests.post(f"{OLLAMA}/api/embed", json={"model": EMBED_MODEL, "input": texts}, timeout=600)
    return r.json()["embeddings"]


def load_chunks():
    chunks = []
    for path in sorted(glob.glob(f"{DATA}/pdfs/*.pdf")):
        title = os.path.basename(path)[:-4].replace("_", " ")
        for page_no, page in enumerate(pymupdf.open(path), start=1):
            words = page.get_text().split()
            for i in range(0, len(words), 150):
                text = " ".join(words[max(0, i - 30): i + 150])
                if len(text) > 200:
                    chunks.append({"title": title, "page": page_no, "text": text})
    return chunks


def prepare():
    for _ in range(60):
        try:
            requests.get(f"{QDRANT}/readyz", timeout=5), requests.get(OLLAMA, timeout=5)
            break
        except requests.RequestException:  
            time.sleep(2)
    for model in (EMBED_MODEL, CHAT_MODEL):
        print("checking model", model, flush=True)
        requests.post(f"{OLLAMA}/api/pull", json={"model": model, "stream": False}, timeout=3600)

    chunks = load_chunks()
    count = requests.post(f"{QDRANT}/collections/{COLLECTION}/points/count", json={"exact": True}).json()
    if count.get("result", {}).get("count") == len(chunks):
        return len(chunks)                                        
    requests.delete(f"{QDRANT}/collections/{COLLECTION}")
    requests.put(f"{QDRANT}/collections/{COLLECTION}", json={"vectors": {"size": 1024, "distance": "Cosine"}})
    for i in range(0, len(chunks), 16):
        batch = chunks[i: i + 16]
        points = [{"id": i + j, "vector": v, "payload": c}
                  for j, (c, v) in enumerate(zip(batch, embed([c["text"] for c in batch])))]
        requests.put(f"{QDRANT}/collections/{COLLECTION}/points?wait=true", json={"points": points})
        print(f"indexed {i + len(batch)}/{len(chunks)} chunks", flush=True)
    return len(chunks)


# ---------------------------------------------------------------- answering one question
def short(x):
    if isinstance(x, dict):
        return {k: short(v) for k, v in x.items()}
    if isinstance(x, list):
        if len(x) > 8 and all(isinstance(v, float) for v in x):
            return [*x[:5], f"... {len(x) - 5} more numbers"]
        return [short(v) for v in x]
    return x


def ask(question):
    trace = []

    def step(title, where, request, call):
        start = time.time()
        response = call()
        trace.append({"step": title, "where": where, "ms": round((time.time() - start) * 1000),
                      "request": short(request), "response": short(response)})
        print(f"{title}: {trace[-1]['ms']} ms", flush=True)
        return response

    kg = step("1. Find facts in the ontology (SPARQL)", "rdflib, inside the app container",
              {"question": question}, lambda: ontology_facts(question))

    body = {"model": EMBED_MODEL, "input": [question]}
    vector = step("2. Turn the question into a vector", f"POST {OLLAMA}/api/embed", body,
                  lambda: requests.post(f"{OLLAMA}/api/embed", json=body).json())["embeddings"][0]

    body = {"query": vector, "limit": TOP_K, "with_payload": True}
    url = f"{QDRANT}/collections/{COLLECTION}/points/query"
    hits = step("3. Find the most similar PDF chunks", f"POST {url}", body,
                lambda: requests.post(url, json=body).json())["result"]["points"]

    excerpts = "\n\n".join(f"[{n}] ({h['payload']['title']}, page {h['payload']['page']})\n{h['payload']['text']}"
                           for n, h in enumerate(hits, 1))
    facts = "\n".join(f"- {f}" for f in kg["facts"]) or "(none)"
    messages = [
        {"role": "system", "content": "Answer the question using ONLY the context. Cite facts from the "
         "knowledge graph as [KG] and document excerpts as [1], [2], ... If the context does not contain "
         "the answer, say so. Answer in the language of the question, in at most 150 words."},
        {"role": "user", "content": f"KNOWLEDGE GRAPH FACTS:\n{facts}\n\nDOCUMENT EXCERPTS:\n{excerpts}"
                                    f"\n\nQUESTION: {question}"},
    ]
    body = {"model": CHAT_MODEL, "messages": messages, "stream": False}
    result = step("4. Generate the answer with the LLM", f"POST {OLLAMA}/api/chat", body,
                  lambda: requests.post(f"{OLLAMA}/api/chat", json=body, timeout=600).json())
    return result["message"]["content"], hits, kg, trace
