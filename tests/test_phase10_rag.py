from simyaci.tools.document import DocumentTool, chunk_text
from simyaci.memory.rag import LocalRAGStore

def test_chunk_text():
    chunks = chunk_text("a" * 2200, chunk_size=1000, overlap=150)
    assert len(chunks) == 3

def test_document_tool_read_and_security(tmp_path):
    f = tmp_path / "not.txt"
    f.write_text("Simyaci yerel belge testi.", encoding="utf-8")
    tool = DocumentTool(base_dir=tmp_path)
    res = tool.read("not.txt")
    assert res.ok and "Simyaci" in res.output
    bad = tool.read("../gizli.txt")
    assert not bad.ok

def test_local_rag_store_fts5(tmp_path):
    with LocalRAGStore(tmp_path / "rag.db") as rag:
        count = rag.index_document("d1", "not.txt", ["Simyaci yerel yapay zeka asistani"])
        assert count == 1
        hits = rag.search("Simyaci")
        assert len(hits) == 1 and hits[0]["doc_id"] == "d1"
