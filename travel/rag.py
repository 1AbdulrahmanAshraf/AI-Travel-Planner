"""Load, clean, split, embed, index, retrieve. No online service required in hash mode."""
import os
from pathlib import Path
from uuid import uuid4
import chromadb
from chromadb.config import Settings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sklearn.feature_extraction.text import HashingVectorizer
from pydantic import BaseModel

ROOT=Path(__file__).resolve().parents[1]

class Hit(BaseModel):
    chunk_id:str
    document:str
    city:str
    text:str
    distance:float

class KnowledgeBase:
    def __init__(self, mode=None):
        self.mode=mode or os.getenv("EMBEDDING_MODE","hash")
        if self.mode=="semantic":
            from sentence_transformers import SentenceTransformer
            self.encoder=SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        elif self.mode=="hash":
            self.encoder=HashingVectorizer(n_features=1024,alternate_sign=False,norm="l2",ngram_range=(1,2))
        else:
            raise ValueError("EMBEDDING_MODE must be hash or semantic")
        self.client=chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
        self.collection=self.client.create_collection("travel_"+uuid4().hex,metadata={"hnsw:space":"cosine"},embedding_function=None)
        splitter=RecursiveCharacterTextSplitter(chunk_size=800,chunk_overlap=150)
        ids=[]; texts=[]; metadata=[]
        for path in sorted((ROOT/"knowledge_base").glob("*.md")):
            city=path.stem.split("_")[0].title()
            cleaned=" ".join(path.read_text(encoding="utf-8").split())
            for i,chunk in enumerate(splitter.split_text(cleaned)):
                ids.append(f"{path.stem}:{i+1}"); texts.append(chunk)
                metadata.append({"document":path.name,"city":city})
        if not texts: raise ValueError("Knowledge base is empty")
        self.collection.add(ids=ids,documents=texts,metadatas=metadata,embeddings=self.embed(texts))
    def embed(self,texts):
        if self.mode=="semantic":
            return self.encoder.encode(texts,normalize_embeddings=True).tolist()
        return self.encoder.transform(texts).toarray().tolist()
    def search(self,city,query,k=4):
        if not query.strip(): raise ValueError("Empty query")
        result=self.collection.query(query_embeddings=self.embed([query]),n_results=min(k,self.collection.count()),where={"city":city},include=["documents","metadatas","distances"])
        return [Hit(chunk_id=i,document=m["document"],city=m["city"],text=d,distance=float(s)) for i,m,d,s in zip(result["ids"][0],result["metadatas"][0],result["documents"][0],result["distances"][0])]
    def close(self):
        self.client.delete_collection(self.collection.name)
