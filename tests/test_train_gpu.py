from tools.train.gpu import Gpu


class FakeHttp:
    def __init__(self, queue=None, ps=None):
        self.queue = queue or {"queue_running": [], "queue_pending": []}
        self.ps = ps or {"models": []}
        self.posts = []

    async def get_json(self, url):
        return self.queue if url.endswith("/queue") else self.ps

    async def post_json(self, url, body):
        self.posts.append((url, body))


def _gpu(http, temps=(50,)):
    t = iter(temps)
    slept = []
    async def sleep(s):
        slept.append(s)
    g = Gpu(http, "http://c", "http://o", temp=lambda: next(t), sleep=sleep)
    return g, slept


async def test_idle_only_when_comfyui_and_ollama_hold_nothing_of_anyone_elses():
    assert (await _gpu(FakeHttp())[0].idle()) == (True, "")
    busy = FakeHttp(queue={"queue_running": [[1, "owner-job", {}]], "queue_pending": []})
    ok, why = await _gpu(busy)[0].idle()
    assert not ok and "ComfyUI" in why
    loaded = FakeHttp(ps={"models": [{"name": "qwen3:8b"}]})
    ok, why = await _gpu(loaded)[0].idle()
    assert not ok and "qwen3:8b" in why


async def test_trains_own_jobs_and_models_do_not_count_as_busy():
    http = FakeHttp(queue={"queue_running": [[1, "ours", {}]], "queue_pending": []}, ps={"models": [{"name": "gemma3:4b"}]})
    g, _ = _gpu(http)
    g.prompts.add("ours"); g.models.add("gemma3:4b")
    assert await g.idle() == (True, "")


async def test_a_hot_gpu_waits_until_it_cools():
    g, slept = _gpu(FakeHttp(), temps=(76, 70, 61))
    await g.cool()
    assert len(slept) == 2


async def test_free_unloads_comfyui_and_only_the_models_train_loaded():
    http = FakeHttp()
    g, _ = _gpu(http)
    g.models.add("gemma3:4b")
    await g.free()
    assert ("http://c/free", {"unload_models": True, "free_memory": True}) in http.posts
    assert ("http://o/api/generate", {"model": "gemma3:4b", "keep_alive": 0}) in http.posts
    assert not g.models


async def test_stop_now_deletes_and_interrupts_only_trains_own_prompts():
    http = FakeHttp(queue={"queue_running": [[1, "ours-running", {}]],
                           "queue_pending": [[2, "ours-waiting", {}], [3, "owner-job", {}]]})
    g, _ = _gpu(http)
    g.prompts |= {"ours-running", "ours-waiting"}
    await g.stop_now()
    assert ("http://c/queue", {"delete": ["ours-waiting"]}) in http.posts
    assert ("http://c/interrupt", {"prompt_id": "ours-running"}) in http.posts
    assert not any("owner-job" in str(b) for _, b in http.posts)


async def test_a_foreign_job_is_the_signal_to_yield():
    http = FakeHttp(queue={"queue_running": [], "queue_pending": [[5, "owner-job", {}]]})
    g, _ = _gpu(http)
    assert await g.owner_wants_it()
