from types import SimpleNamespace as N

from narrator.client import NarratorClient


async def _ask(vram, name="qwen3:8b"):
    gone = []

    async def generate(**kw): gone.append(kw)
    async def ps(): return N(models=[N(model=name, name=name, size=6000, size_vram=vram)])
    c = NarratorClient(generate_fn=generate)
    c._client = N(ps=ps)
    return [await c.back_on_card(pause=0), await c.back_on_card(pause=0)], gone


async def test_a_storyteller_stuck_on_the_processor_is_moved_once():
    said, gone = await _ask(900)
    assert said == [True, False] and gone == [{"model": "qwen3:8b", "keep_alive": 0}]  # not again every turn


async def test_one_on_the_card_or_somebody_elses_model_is_left_alone():
    assert (await _ask(6000))[1] == [] and (await _ask(900, "qwen3-vl:4b"))[1] == []


async def test_no_answer_never_costs_a_turn():
    c = NarratorClient()
    c._client = N()
    assert await c.back_on_card(pause=0) is False
