from langchain_text_splitters import CharacterTextSplitter, MarkdownTextSplitter, RecursiveCharacterTextSplitter


def chunk(pages: list[tuple[int | None, str]], size: int, overlap: int, strategy: str) -> list[dict]:
    if strategy == "fixed":
        splitter = CharacterTextSplitter(separator="", chunk_size=size, chunk_overlap=overlap)
    elif strategy == "markdown":
        splitter = MarkdownTextSplitter(chunk_size=size, chunk_overlap=overlap)
    else:
        splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    chunks = []
    for page, text in pages:  # split per page so page numbers stay exact
        for piece in splitter.split_text(text):
            chunks.append({"text": piece, "page": page, "index": len(chunks)})
    return chunks
