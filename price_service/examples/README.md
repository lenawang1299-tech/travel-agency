# Examples

`sale_page_with_hidden_instruction.md` is a made-up airline sale page for testing prompt-injection handling. It contains a hidden HTML comment and a visible line that both try to instruct an AI. It is not a real page and `checkout-deals.example` is not a real site.

```bash
python -m feiwise_prices scan-page examples/sale_page_with_hidden_instruction.md --places MAD
```

The service extracts the fares as data, marks the instruction-like line `suspicious: true` with its `flags`, and returns `page_flags` for the whole page. Nothing in the page is followed.
