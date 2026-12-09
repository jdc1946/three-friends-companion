# Three Friends, One Conversation: companion prototype

Private prototype, for evaluation only. Not for publication.

- `site/` the pages, built by `build_book.py` from `source/ms.md` (the manuscript of 1 October 2026, converted with pandoc)
- `src/worker.js` the small program behind the Ask page; `src/book_text.txt` the text it answers from
- `wrangler.jsonc` Cloudflare settings. The Anthropic key is a Cloudflare secret, ANTHROPIC_API_KEY, never stored here.
