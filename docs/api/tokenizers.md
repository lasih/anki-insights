# Tokenizers

Use `build_tokenizer("en")` or `build_tokenizer("zh")`. Supported aliases also include English, Mandarin/Chinese/cn, French/fr, Spanish/es, Indonesian/id, Japanese/ja/jp, and Vietnamese/vi. Language names are case-insensitive.

Custom tokenizers only need `tokenize(text: str) -> set[str]`. The set represents unique vocabulary, so it should not be used to count total word occurrences.

```python
class WhitespaceTokenizer:
    def tokenize(self, text: str) -> set[str]:
        return set(text.lower().split())
```

Mandarin defaults to OpenCC `t2s` conversion and jieba word segmentation. `MandarinTokenizer(use_opencc=False)` preserves script distinctions. spaCy model availability affects lemmatization; warnings identify fallback to surface words.

::: anki_insights.tokenizers
