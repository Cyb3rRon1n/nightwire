import base64
from pathlib import Path

import pytest

from narrator.image_backend import FluxWorkerBackend


def _fake_http_fn(response: dict, seen: dict):
    async def http_fn(payload: dict) -> dict:
        seen["payload"] = payload
        return response

    return http_fn


@pytest.mark.asyncio
async def test_generate_portrait_calls_http_fn_with_no_references(tmp_path):
    (tmp_path / "img1.png").write_bytes(b"fake-png-bytes")
    seen = {}
    backend = FluxWorkerBackend(
        output_dir=tmp_path,
        http_fn=_fake_http_fn({"id": "img1"}, seen),
    )

    result = await backend.generate_portrait("a lean netrunner in a rain-slicked jacket")

    assert result == b"fake-png-bytes"
    assert seen["payload"]["prompt"] == "a lean netrunner in a rain-slicked jacket"
    assert seen["payload"]["aspect"] == "portrait"
    assert seen["payload"]["width"] == 384
    assert seen["payload"]["height"] == 512
    assert seen["payload"]["references"] == []
    assert seen["payload"]["backend"] == "sdnq-hs"


@pytest.mark.asyncio
async def test_generate_scene_encodes_reference_files_as_data_urls(tmp_path):
    ref_path = tmp_path / "portrait.png"
    ref_path.write_bytes(b"\x89PNG-ref-bytes")
    (tmp_path / "img2.png").write_bytes(b"fake-scene-bytes")
    seen = {}
    backend = FluxWorkerBackend(
        output_dir=tmp_path,
        http_fn=_fake_http_fn({"id": "img2"}, seen),
    )

    result = await backend.generate_scene("a rain-slicked alley, neon signs", [str(ref_path)])

    assert result == b"fake-scene-bytes"
    assert seen["payload"]["aspect"] == "square"
    assert seen["payload"]["width"] == 512
    assert seen["payload"]["height"] == 512
    references = seen["payload"]["references"]
    assert len(references) == 1
    expected_b64 = base64.b64encode(b"\x89PNG-ref-bytes").decode()
    assert references[0] == {"dataUrl": f"data:image/png;base64,{expected_b64}"}


@pytest.mark.asyncio
async def test_generate_portrait_encodes_reference_photos_as_provided_data_urls(tmp_path):
    (tmp_path / "img4.png").write_bytes(b"fake-portrait-bytes")
    seen = {}
    backend = FluxWorkerBackend(
        output_dir=tmp_path,
        http_fn=_fake_http_fn({"id": "img4"}, seen),
    )

    result = await backend.generate_portrait(
        "a lean netrunner",
        reference_photos=["data:image/png;base64,QUJD"],
    )

    assert result == b"fake-portrait-bytes"
    assert seen["payload"]["references"] == [{"dataUrl": "data:image/png;base64,QUJD"}]


@pytest.mark.asyncio
async def test_generate_portrait_only_sends_the_first_two_reference_photos(tmp_path):
    (tmp_path / "img5.png").write_bytes(b"x")
    seen = {}
    backend = FluxWorkerBackend(output_dir=tmp_path, http_fn=_fake_http_fn({"id": "img5"}, seen))
    photos = [f"data:image/png;base64,PHOTO{i}" for i in range(3)]

    await backend.generate_portrait("a fixer", reference_photos=photos)

    assert seen["payload"]["references"] == [{"dataUrl": photos[0]}, {"dataUrl": photos[1]}]


@pytest.mark.asyncio
async def test_generate_scene_only_sends_the_first_two_references(tmp_path):
    paths = []
    for i in range(4):
        p = tmp_path / f"ref{i}.png"
        p.write_bytes(f"ref-{i}".encode())
        paths.append(str(p))
    (tmp_path / "img3.png").write_bytes(b"x")
    seen = {}
    backend = FluxWorkerBackend(output_dir=tmp_path, http_fn=_fake_http_fn({"id": "img3"}, seen))

    await backend.generate_scene("a scene", paths)

    # The real worker (frontend/image_server/optimized_image_server.py's
    # prepare_reference_paths) only ever reads references[:2] - sending more
    # is silently wasted bandwidth, not an error, but there's no reason to.
    assert len(seen["payload"]["references"]) == 2


from narrator.comfyui_backend import ComfyUIBackend
from narrator.image_backend import create_image_backend


def test_create_image_backend_defaults_to_comfyui(monkeypatch):
    monkeypatch.delenv("IMAGE_BACKEND", raising=False)

    backend = create_image_backend()

    assert isinstance(backend, ComfyUIBackend)


def test_create_image_backend_flux_worker_is_opt_in(monkeypatch):
    monkeypatch.setenv("IMAGE_BACKEND", "flux_worker")

    assert isinstance(create_image_backend(), FluxWorkerBackend)


def test_create_image_backend_selects_comfyui(monkeypatch):
    monkeypatch.setenv("IMAGE_BACKEND", "comfyui")
    monkeypatch.setenv("COMFYUI_URL", "http://192.168.10.41:8188")
    monkeypatch.setenv("COMFYUI_CHECKPOINT", "v1-5-pruned-emaonly-fp16.safetensors")

    backend = create_image_backend()

    assert isinstance(backend, ComfyUIBackend)
    assert backend.checkpoint == "v1-5-pruned-emaonly-fp16.safetensors"


def test_create_image_backend_rejects_unknown_value(monkeypatch):
    monkeypatch.setenv("IMAGE_BACKEND", "not-a-real-backend")

    with pytest.raises(ValueError, match="not-a-real-backend"):
        create_image_backend()


def test_create_image_backend_comfyui_defaults_to_noobai(monkeypatch):
    from narrator.image_backend import create_image_backend
    monkeypatch.setenv("IMAGE_BACKEND", "comfyui")
    for k in ("COMFYUI_PROFILE", "COMFYUI_CHECKPOINT", "COMFYUI_LORA", "COMFYUI_LORA_STRENGTH",
              "COMFYUI_SAMPLER", "COMFYUI_SCHEDULER", "COMFYUI_CFG"):
        monkeypatch.delenv(k, raising=False)
    b = create_image_backend()
    assert b.wants_tags and b.checkpoint == "NoobAI-XL-Vpred-v1.0.safetensors"
    assert b.lora == "Smooth_Booster_v3.safetensors" and b.lora_strength == 0.6
    monkeypatch.setenv("COMFYUI_PROFILE", "sd15")
    b = create_image_backend()
    assert not b.wants_tags and b.checkpoint == "v1-5-pruned-emaonly-fp16.safetensors"


def test_create_image_backend_reads_sampler_overrides(monkeypatch):
    from narrator.image_backend import create_image_backend
    monkeypatch.setenv("IMAGE_BACKEND", "comfyui")
    monkeypatch.setenv("COMFYUI_SAMPLER", "dpmpp_2m_sde")
    monkeypatch.setenv("COMFYUI_SCHEDULER", "beta")
    monkeypatch.setenv("COMFYUI_CFG", "5.0")
    b = create_image_backend()
    assert (b.sampler, b.scheduler, b.cfg) == ("dpmpp_2m_sde", "beta", 5.0)


def test_flux_worker_does_not_want_tags(monkeypatch):
    from narrator.image_backend import create_image_backend
    monkeypatch.setenv("IMAGE_BACKEND", "flux_worker")
    assert create_image_backend().wants_tags is False


@pytest.mark.parametrize("value,expected", [(None, "Smooth_Booster_v3.safetensors"), ("", "Smooth_Booster_v3.safetensors"),
                                            ("none", None), ("NONE", None), ("my.safetensors", "my.safetensors")])
def test_comfyui_lora_env(monkeypatch, value, expected):
    monkeypatch.setenv("IMAGE_BACKEND", "comfyui")
    monkeypatch.delenv("COMFYUI_PROFILE", raising=False)
    if value is None:
        monkeypatch.delenv("COMFYUI_LORA", raising=False)
    else:
        monkeypatch.setenv("COMFYUI_LORA", value)
    assert create_image_backend().lora == expected


def test_comfyui_empty_compose_passthrough_uses_defaults(monkeypatch):
    monkeypatch.setenv("IMAGE_BACKEND", "comfyui")
    for k in ("COMFYUI_PROFILE", "COMFYUI_CHECKPOINT", "COMFYUI_LORA", "COMFYUI_LORA_STRENGTH",
              "COMFYUI_SAMPLER", "COMFYUI_SCHEDULER", "COMFYUI_CFG"):
        monkeypatch.setenv(k, "")
    b = create_image_backend()
    assert b.wants_tags and b.lora_strength == 0.6 and b.checkpoint == "NoobAI-XL-Vpred-v1.0.safetensors"
