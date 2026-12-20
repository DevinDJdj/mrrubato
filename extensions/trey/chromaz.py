import asyncio
from datetime import datetime
import re
import random

import chromadb
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
import sys
#Local imports
sys.path.insert(0, 'c:/devinpiano/') #config.json path
sys.path.insert(1, 'c:/devinpiano/music/') #config.py path Base project path
sys.path.insert(2, 'c:/devinpiano/music/mrrubato') #config.py path Base project path

from chromadb.utils import embedding_functions

import extensions.trey.playwrighty as playwrighty
import requests
from bs4 import BeautifulSoup

random_decay = 0.99
client = None
current_id = 0
topic_map = {} #topic -> URL list

def get_name(topic):
    clean = re.sub(r'[^a-zA-Z0-9]', '_', topic)
    top = clean
    return top

def load_chromaz(topic, ollama_ef=None):
    #load from persistent DB from book topic directory FULL..
    global client
    if client is None:
        client = init_chromaz(True) #test persistence..

    top = get_name(topic)
    coll = client.get_or_create_collection(name=top, embedding_function=ollama_ef)
    if topic not in topic_map:
        #only load once.. 
        topic_map[topic] = []

        unique_urls = list({metadata["url"]: metadata for metadata in coll.get()["metadatas"] if "url" in metadata}.values())
        
        for metadata in unique_urls:
            metadata['=='] = 0 #set to 0 references..
            topic_map[topic].append(metadata)

    return coll

def init_chromaz(persist=False, path="./my_chroma_db"):

    global client
    if client is None:
        if persist:
            client = chromadb.PersistentClient(path=path)
        else:
            client = chromadb.Client()

    return client

def get_chunks(text, max_len=1000):
    chunks = []
    current_chunk = ""
    for line in text.split("\n"):
        current_chunk += line + "\n"
        if len(current_chunk) > max_len:
            chunks.append(current_chunk)
            current_chunk = ""
    if current_chunk:
        chunks.append(current_chunk)
    return chunks  # Simple chunking by newline, can be replaced with more sophisticated chunking

mod_len_map = {"en": 1000, "fr": 1000, "ja": 500}
def mod_length(lang):
    return mod_len_map.get(lang, 1000)


background_tasks: set[asyncio.Task] = set()

def _log_task_error(task: asyncio.Task) -> None:
    background_tasks.discard(task)
    if not task.cancelled():
        exc = task.exception()
        if exc:
            logger.exception("Chroma task failed", exc_info=exc)

def enqueue_chromaz_add(collection, chunks, metadatas, ids) -> asyncio.Task:
    task = asyncio.create_task(
        asyncio.to_thread(
            collection.add,
            documents=chunks,
            metadatas=metadatas,
            ids=ids,
        )
    )
    background_tasks.add(task)
    task.add_done_callback(_log_task_error)
    return task

def enqueue_chromaz_remove(collection, url) -> asyncio.Task:
    task = asyncio.create_task(
        asyncio.to_thread(
            collection.delete,
            where={"#": url}
        )
    )
    background_tasks.add(task)
    task.add_done_callback(_log_task_error)
    return task

def add_data(topic, text, url="", lang="en", embedding='nomic-embed-text-v2-moe'):
    if (url in [metadata['url'] for metadata in topic_map.get(topic, [])]):
        remove_data(topic, "", url=url)
        #refresh data..
    ollama_ef = embedding_functions.OllamaEmbeddingFunction(
    url="http://localhost:11434",
    model_name=embedding  # Ensure 'embedding' variable holds your model string, e.g., 'nomic-embed-text'
    )    
    collection = load_chromaz(topic, ollama_ef)
    #adjust max_len based on language
    max_len = mod_length(lang)
    chunks = get_chunks(text, max_len=max_len)
    metadatas = []
    current_offset = 0
    ids = []
    import hashlib
    ids = [hashlib.sha256(doc.encode()).hexdigest() for doc in chunks]
    now = datetime.now().timestamp()
    for i, chunk in enumerate(chunks):
        #== is number of times referenced.  Dont decay as quickly if referenced..
        #cant use # as reserved in chromadb
        metadatas.append({"url": url, ":": current_offset, "**": topic, '..': now, '==': 0})
        current_offset += len(chunk)
        global current_id
        #ids.append(f"{current_id}")
        #current_id += 1

    print(f"Adding data with IDs: {ids}")
    logger.info(f";**{topic} {collection.count()}")
    logger.info(f";**{topic} Adding data {len(ids)} chunks with URL: {url}")
    #do we need upsert?  dont worry about for now, very unlikely to re-add
    
    enqueue_chromaz_add(collection, chunks, metadatas, ids)
    #await asyncio.to_thread(collection.add,        documents=chunks,        metadatas=metadatas,        ids=ids    )
    # collection.add(
    #     documents=chunks,
    #     metadatas=metadatas,
    #     ids=ids
    # )

    #do random decay..
    decay(topic, collection)


def decay(topic, collection):
    if (topic in topic_map and len(topic_map[topic]) > 100):
        print(f"Decaying data for topic: {topic}")
        for metadata in topic_map[topic]:
            now = datetime.now().timestamp()
            if ('..' in metadata and now -metadata['..'] > 30 * 24 * 3600):  # decay if older than ? 1 month for now
                if ('==' in metadata and metadata['=='] == 0):
                    #remove
                    if (random.random() <  random_decay):  # 99% chance to keep for now
                        remove_data(topic, "", url=metadata['url'])


def remove_data(topic, text, url="", lang="en", embedding='nomic-embed-text-v2-moe'):
    ollama_ef = embedding_functions.OllamaEmbeddingFunction(
    url="http://localhost:11434",
    model_name=embedding  # Ensure 'embedding' variable holds your model string, e.g., 'nomic-embed-text'
    )
    collection = load_chromaz(topic, ollama_ef)

    logger.info(f"Removing data with URL: {url}")
    #await asyncio.to_thread(collection.delete,        where={"#": url})
    enqueue_chromaz_remove(collection, url)


def search_data(topic, query, embedding='nomic-embed-text-v2-moe', limit=5):
    ollama_ef = embedding_functions.OllamaEmbeddingFunction(
        url="http://localhost:11434",
        model_name=embedding
    )
    collection = load_chromaz(topic, ollama_ef)
    results = collection.query(
        query_texts=[query],
        n_results=limit
    )

    #dont like this return structure, but..
    logger.info(f"Search results for topic: {topic} with query: {query}")
    logger.info(f"Results: {results}")
    if (len(results["ids"]) == 0 or len(results["ids"][0]) == 0):
        logger.info("No results found.")
        logger.info(f"Document count: {collection.count()} for topic: {topic}")
        return []
    ids = results["ids"]
    documents = results["documents"]
    distances = results["distances"]
    metadatas = results["metadatas"]
    #create struct with each 
    ret = []

    for i in range(len(ids)):
        for j in range(len(ids[i])):
            ret.append({
                "id": ids[i][j],
                "document": documents[i][j],
                "distance": distances[i][j],
                "metadata": metadatas[i][j] if metadatas else None
            })
            metadatas[i][j]['=='] += 1
            #find in topic_map and increment

            if ('#' in metadatas[i][j] and metadatas[i][j]['#'] in topic_map[topic]):
                #get topic_map entry for this URL
                match = next((obj for obj in topic_map[topic] if obj['url'] == metadatas[i][j]['url']), None)
                if match and '==' in match:
                    match['=='] += 1

    return ret

if (__name__ == "__main__"):

#    qdrant = QdrantClient(":memory:") # Create in-memory Qdrant instance, for testing, CI/CD
    # OR
#    client = QdrantClient(path="path/to/db")  # Persists changes to disk, fast prototyping
    init_chromaz()
#    load_chromaz(topic="demo_collection")

    myurl = "https://www.gutenberg.org/cache/epub/1/pg1-images.html"
    mydata = BeautifulSoup(requests.get(myurl).text, "html.parser")
    texts = [p.get_text() for p in mydata.find_all("p")]
    add_data(topic="demo_collection", text="\n".join(texts), url=myurl, lang="en")
    results = search_data(topic="demo_collection", query="What rights do all people have?")


    for result in results:
        print(result)
