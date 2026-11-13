# chroma_poc.py
import streamlit as st
from PyPDF2 import PdfReader
from langchain.vectorstores import Chroma
from langchain.embeddings import HuggingFaceEmbeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter
import os, shutil
from openai import OpenAI

from dotenv import load_dotenv

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

client = OpenAI(api_key=OPENAI_API_KEY)
# ---------- Embedding model ----------
embedding_model = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
PERSIST_DIR = "./chroma_store"

# ---------- Load Chroma ----------
def load_chroma():
    if os.path.exists(PERSIST_DIR):
        return Chroma(persist_directory=PERSIST_DIR, embedding_function=embedding_model)
    return None

# ---------- CRUD Operations ----------
def create_chroma(texts):
    db = Chroma.from_texts(texts=texts, embedding=embedding_model, persist_directory=PERSIST_DIR)
    db.persist()
    return db

def add_text_to_chroma(new_text):
    db = load_chroma()
    if db:
        db.add_texts([new_text])
        db.persist()

def delete_chroma_collection():
    if os.path.exists(PERSIST_DIR):
        shutil.rmtree(PERSIST_DIR)

# ---------- Extract PDF Text ----------
def extract_and_split_text(pdf_file):
    reader = PdfReader(pdf_file)
    text = ""
    for page in reader.pages:
        text += page.extract_text() + "\n"

    # Split into smaller chunks (good for Q&A documents)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "Q", "A", ".", "?"]
    )
    return splitter.split_text(text)

# ---------- Streamlit UI ----------
st.title("📘 ChromaDB Q&A Demo")

# Upload PDF
uploaded_file = st.file_uploader("Upload a PDF", type=["pdf"])
if uploaded_file:
    chunks = extract_and_split_text(uploaded_file)
    st.success(f"✅ PDF processed into {len(chunks)} chunks")
    create_chroma(chunks)
    st.info("Document stored in ChromaDB.")

# # Add more text
# new_text = st.text_area("Add more text to Chroma collection")
# if st.button("Add text"):
#     if new_text:
#         add_text_to_chroma(new_text)
#         st.success("Text added!")

# Query
query = st.text_input("Ask a question:")
if query:
    db = load_chroma()
    if db:
        results = db.similarity_search(query, k=3)
        context = "\n".join([r.page_content for r in results])

        prompt_messages = [
            {
                "role": "system",
                # "content": (
                #     "You are a helpful assistant. Only answer questions using the "
                #     "information explicitly provided in the document context. "
                #     "Do not use any prior knowledge, external sources, or make assumptions. "
                #     "If the answer is not found in the provided context, respond exactly with: "
                #     "'The answer is not available in the provided document.' "
                #     "You may rephrase or summarize information from the context to make it "
                #     "more human-readable, but you must not introduce any new facts or content "
                #     "beyond what is provided."
                # )
                "content": (
    "You are a helpful assistant. Use only the information provided in the document context "
    "to answer questions. Don’t rely on outside knowledge or make assumptions. "
    "If the context doesn’t contain the answer, simply reply with: "
    "'The answer is not available in the provided document.' "
    "When you explain, speak in a natural, conversational way—like a person would—"
    "while still keeping the answer faithful to the context."
)

            },
            {
                "role": "user",
                "content": f"Document Context:\n{context}\n\nQuestion:\n{query}"
            }
        ]

        with st.spinner("Thinking..."):
            response = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=prompt_messages,
                max_tokens=512,
                temperature=0.7
            )
            answer = response.choices[0].message.content.strip()

        st.subheader("Answer")
        st.markdown(answer)

        # st.subheader("Retrieved Context")
        # for r in results:
        #     st.markdown(f"- {r.page_content.strip()}")
    else:
        st.warning("No documents found in Chroma.")

if "show_docs" not in st.session_state:
    st.session_state.show_docs = False

# Button to toggle
if st.button("📂 Show / Hide Stored Docs"):
    st.session_state.show_docs = not st.session_state.show_docs

# If expanded, show documents
if st.session_state.show_docs:
    db = load_chroma()
    if db:
        data = db.get(include=["documents", "embeddings"])  # load docs + embeddings
        docs = data["documents"]
        embeddings = data["embeddings"]

        total_docs = len(docs)
        st.write(f"📚 Total Documents: {total_docs}")

        # Show only first 5 previews
        for i in range(min(5, total_docs)):
            st.markdown(f"### 📄 Document {i+1}")
            st.write(docs[i][:200] + "...")  # preview first 200 chars
            st.markdown("**🔑 Embedding (truncated):**")
            st.write(embeddings[i][:10])  # show first 10 numbers of embedding

# Delete collection
if st.button("Delete Chroma Collection"):
    delete_chroma_collection()
    st.success("Collection deleted!")



