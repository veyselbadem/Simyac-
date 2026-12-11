from pathlib import Path
import pytest
from simyaci.adapters.flux2_adapter import Flux2KleinAdapter


def test_flux2_dummy_generation_and_unload(tmp_path: Path) -> None:
    adapter = Flux2KleinAdapter(
        model_path=tmp_path / "missing-model",
        output_dir=tmp_path / "out",
        use_dummy=True,
    )
    res = adapter.generate(
        prompt="Sisli bir ormanda antik tas kule",
        width=512,
        height=512,
        num_inference_steps=4,
        seed=42,
    )
    assert Path(res.image_path).exists()
    assert res.prompt == "Sisli bir ormanda antik tas kule"
    assert res.seed == 42
    assert res.steps == 4
    assert res.width == 512
    assert res.height == 512
    assert res.backend == "dummy"

    adapter.unload()
    assert adapter.is_loaded is False


def test_flux2_missing_model_raises(tmp_path: Path) -> None:
    adapter = Flux2KleinAdapter(
        model_path=tmp_path / "nonexistent",
        output_dir=tmp_path / "out",
        use_dummy=False,
    )
    with pytest.raises(FileNotFoundError):
        adapter.load()
