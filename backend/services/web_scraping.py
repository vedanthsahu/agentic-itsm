from langchain_community.document_loaders import RecursiveUrlLoader
from bs4 import BeautifulSoup
import os
import re


def clean_html(html: str) -> str:    
    soup = BeautifulSoup(html, "html.parser")

    # Remove unwanted tags
    for tag in soup(["nav", "footer", "header", "form", "script", "style", "noscript", "svg"]):
        tag.decompose()

    # Try to locate main content area
    main_content = soup.find("main") or soup.find("article") or soup.find("div", {"class": "main-content"})
    if main_content:
        text = main_content.get_text(separator=" ", strip=True)
    else:
        text = soup.get_text(separator=" ", strip=True)

    # Clean up excessive whitespace
    text = " ".join(text.split())
    return text


def sanitize_filename(name):
    """Clean string to be used safely as a filename."""
    name = re.sub(r'[\\/*?:"<>|]', "_", name)
    return name.strip()[:100]  # limit to 100 chars


from datetime import datetime

def scrape_website(url: str, output_dir: str = "./graphdatabase/inputs") -> list:
    """
    Recursively scrape text from a website and save each page as a uniquely named .txt file.
    Existing files in 'inputs' are NOT deleted or overwritten.
    """
    print(f"🔹 Loading: {url}")
    loader = RecursiveUrlLoader(
        url=url,
        max_depth=1,
        extractor=lambda html: clean_html(html)
    )

    docs = loader.load()
    os.makedirs(output_dir, exist_ok=True)

    saved_files = []
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    for i, doc in enumerate(docs):
        # Generate a unique filename using timestamp
        base_name = sanitize_filename(doc.metadata.get("source", f"page_{i}"))
        filename = f"{base_name}_{timestamp}.txt"
        file_path = os.path.join(output_dir, filename)

        content = f"Source: {doc.metadata.get('source', url)}\n"
        content += f"Title: {doc.metadata.get('title', 'Untitled')}\n\n"
        content += doc.page_content

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)

        saved_files.append(file_path)
        print(f"✅ Saved: {file_path}")

    print(f"📁 Scraping complete — {len(saved_files)} files saved in '{output_dir}'")
    print("📂 Current input folder contents:", os.listdir(output_dir))
    return saved_files


