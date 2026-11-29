---
name: no-emdash
description: "Prose style rules for all writing contexts: avoid em-dashes, explanatory parentheses, litotes, and throat-clearing openers. Use when writing papers, blog posts, emails, course material, documentation, or any non-code prose. Pairs with architecture-writing-guide for technical posts."
---

## Rules

**No em-dashes (—):** Use a period, comma, semicolon, or colon instead.
- ❌ The provider runs before every call — you do not need to invoke it manually.
- ✅ The provider runs before every call. You do not need to invoke it manually.

**No explanatory parentheses:** Rephrase into a following sentence. Exceptions: code notation, legal naming, AsciiDoc link patterns.
- ❌ The Microsoft Agents Framework (MAF) supports context providers.
- ✅ The Microsoft Agents Framework supports context providers. The rest of this course uses **MAF** for short.

**One claim per sentence:** When a dash, semicolon, or parenthetical is doing the work of appending a citation, example, or justification onto the main claim, split them into separate sentences instead. Swapping the em-dash for a comma or semicolon does not fix this. The sentence is still overloaded; it needs to be split, or the extra detail needs to be cut.
- ❌ Vector-only RAG hallucinates on multi-hop questions — the hotel workshop's Module 02 (`2.1_vector_rag_hallucinates.ipynb`) runs this as a live side-by-side test.
- ✅ Vector-only RAG hallucinates on multi-hop questions. The hotel workshop's Module 02 demonstrates this with a live side-by-side test.

**Plain words over jargon stacking:** Default to short sentences and everyday words. A longer sentence is fine when one idea needs its supporting clause to land, but not as a way to smuggle in a second, unrelated fact.
- ❌ How GraphRAG combines semantic search with graph traversal to provide richer context, multi-hop reasoning, explainability, and a lower risk of hallucination over traditional RAG.
- ✅ GraphRAG combines semantic search with graph traversal. This adds richer context and multi-hop reasoning, and it lets you trace how an answer was found.

**Complete the sentence after `**Label:**`:** The bold label is not the subject of the sentence that follows it. Give the description half its own subject and verb; do not let it run on as a verb phrase that grammatically depends on the label.
- ❌ **Vector-only RAG failure modes:** hallucinates on aggregation, counting, multi-hop, and out-of-domain queries.
- ✅ **Vector-only RAG failure modes:** Vector-only RAG hallucinates on aggregation, counting, multi-hop, and out-of-domain queries.

**No litotes (double negatives):** Use the direct positive form.
- ❌ This approach is not uncommon in production deployments.
- ✅ This approach is common in production deployments.

**No throat-clearing openers:** Start with the point. Delete sentences that announce what is about to be said or recap what was just covered.
- ❌ In this section, we will explore how the agent processes requests.
- ❌ Now that we've seen how ingestion works, let's look at retrieval.
- ✅ The agent processes requests by querying the graph, then ranking results by confidence score.

## Checklist
- [ ] Replace `—` with comma, period, or colon.
- [ ] Split any sentence where a dash, semicolon, or parenthetical appends a citation or justification onto the main claim.
- [ ] Cut a compound sentence into two if it holds more than one fact or idea.
- [ ] Check each `**Label:**` bullet: does the text after the colon have its own subject and verb, or does it run on as a fragment depending on the label?
- [ ] Rephrase explanatory `(…)` into a following sentence.
- [ ] Replace "not un-", "not im-", "not unlike" with the direct positive form.
- [ ] Delete "In this section, we will..." and similar throat-clearing openers.
