import unittest

from seo_agent.config import Config, ProviderSettings
from seo_agent.llm.base import LLMError, extract_json_object
from seo_agent.llm.router import LLMRouter


class TestLLMProviders(unittest.TestCase):
    def _cfg(self) -> Config:
        return Config(
            default_provider="auto",
            gemini=ProviderSettings("gemini", "g-key", "gemini-2.5-flash", "https://gemini.mock"),
            openai=ProviderSettings("openai", "o-key", "gpt-4.1-mini", "https://openai.mock"),
            perplexity=ProviderSettings("perplexity", "p-key", "sonar-pro", "https://pplx.mock"),
            claude=ProviderSettings("claude", "c-key", "claude-sonnet-4-5", "https://claude.mock"),
        )

    def test_all_four_providers_payload_and_response(self) -> None:
        calls: list[tuple[str, dict[str, str], dict]] = []

        def fake_post(url: str, headers: dict[str, str], payload: dict, timeout: int) -> dict:
            calls.append((url, headers, payload))
            if "gemini.mock" in url:
                return {
                    "candidates": [
                        {
                            "content": {"parts": [{"text": "gemini-ok"}]},
                            "groundingMetadata": {"groundingChunks": [{"web": {"uri": "https://src.g"}}]},
                        }
                    ]
                }
            if "openai.mock" in url:
                return {"model": "gpt-4.1-mini", "choices": [{"message": {"content": "openai-ok"}}]}
            if "pplx.mock" in url:
                return {
                    "model": "sonar-pro",
                    "choices": [{"message": {"content": "perplexity-ok"}}],
                    "citations": ["https://example.org/study"],
                    "search_results": [{"url": "https://example.org/study", "title": "Study"}],
                }
            if "claude.mock" in url:
                return {"model": "claude-sonnet-4-5", "content": [{"type": "text", "text": "claude-ok"}]}
            raise AssertionError(f"Unexpected URL: {url}")

        cfg = self._cfg()
        g = LLMRouter(cfg, preferred="gemini", transport=fake_post).generate("hi", system="sys", json_mode=True)
        o = LLMRouter(cfg, preferred="openai", transport=fake_post).generate("hi", system="sys", json_mode=True)
        p = LLMRouter(cfg, preferred="perplexity", transport=fake_post).generate("hi", system="sys", json_mode=True)
        c = LLMRouter(cfg, preferred="claude", transport=fake_post).generate("hi", system="sys", json_mode=True)

        self.assertEqual((g.provider, g.text, g.citations), ("gemini", "gemini-ok", ["https://src.g"]))
        self.assertEqual((o.provider, o.text), ("openai", "openai-ok"))
        self.assertEqual((p.provider, p.text, p.citations), ("perplexity", "perplexity-ok", ["https://example.org/study"]))
        self.assertEqual(len(p.search_results), 1)
        self.assertEqual((c.provider, c.text), ("claude", "claude-ok"))

        # Verify auth headers per provider
        self.assertEqual(calls[0][1]["x-goog-api-key"], "g-key")
        self.assertEqual(calls[1][1]["Authorization"], "Bearer o-key")
        self.assertEqual(calls[2][1]["Authorization"], "Bearer p-key")
        self.assertEqual(calls[3][1]["x-api-key"], "c-key")
        self.assertIn("anthropic-version", calls[3][1])

    def test_router_prefers_perplexity_for_web_search_and_falls_back(self) -> None:
        cfg = self._cfg()

        def failing_gemini(url: str, headers: dict[str, str], payload: dict, timeout: int) -> dict:
            if "gemini.mock" in url:
                raise LLMError("quota exceeded")
            return {"model": "gpt-4.1-mini", "choices": [{"message": {"content": "fallback-openai"}}]}

        router = LLMRouter(cfg, preferred="auto", transport=failing_gemini)
        self.assertEqual(router.candidate_order(prefer_web_search=True)[0], "perplexity")
        resp = router.generate("audit summary")
        self.assertEqual(resp.provider, "openai")
        self.assertEqual(resp.text, "fallback-openai")

    def test_extract_json_object_handles_fences(self) -> None:
        raw = 'Sure! Here is JSON:\n```json\n{"action": "final", "answer": "done"}\n```'
        parsed = extract_json_object(raw)
        self.assertEqual(parsed, {"action": "final", "answer": "done"})


if __name__ == "__main__":
    unittest.main()
