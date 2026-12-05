import pytest
from simyaci.vision.processor import validate_image_bytes, encode_image_data_url
from simyaci.web.approval import ApprovalManager

def test_validate_image_bytes():
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    assert validate_image_bytes(png) == "image/png"
    assert encode_image_data_url(png, "image/png").startswith("data:image/png;base64,")
    with pytest.raises(ValueError):
        validate_image_bytes(b"not-an-image")

def test_approval_manager():
    mgr = ApprovalManager()
    rid = mgr.create_request("git push --force", "Yuksek risk")
    assert len(mgr.list_pending()) == 1
    assert mgr.resolve(rid, True) is True
    assert mgr.get_status(rid) == "approved"
    assert len(mgr.list_pending()) == 0
