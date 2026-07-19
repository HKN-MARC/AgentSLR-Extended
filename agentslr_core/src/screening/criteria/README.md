# Screening Criteria Files

This directory holds per-topic inclusion and exclusion criteria files used to
populate the LLM screening prompts.

## File naming convention

For a topic named `my_review` (the value you pass to `--topic`), create two files:

```
src/screening/criteria/my_review_inclusion.md
src/screening/criteria/my_review_exclusion.md
```

These files are automatically detected at runtime.  You can also pass explicit
paths via CLI:

```
--inclusion-criteria-file path/to/inclusion.md
--exclusion-criteria-file path/to/exclusion.md
```

## File format

Plain Markdown.  Number the criteria for clarity.  The content is inserted
verbatim into the screening prompt, so keep the language precise and unambiguous.

### Example inclusion criteria (`my_review_inclusion.md`)

```markdown
1. **Topic relevance**: Must be directly about [your topic].
2. **Language**: English only.
3. **Study type**: Peer-reviewed, original empirical research.
4. **Population**: Human subjects (or animal studies reporting transmission
   parameters where applicable).
5. **Content**: Must report at least one quantitative outcome relevant to
   [your specific outcomes of interest].
```

### Example exclusion criteria (`my_review_exclusion.md`)

```markdown
1. Not directly about [your topic].
2. Non-English language.
3. Conference abstracts, posters, letters, editorials, or opinion pieces.
4. In-vitro or purely computational studies with no empirical component.
5. Case reports with fewer than [N] subjects.
6. Duplicate publications (retain the most complete version).
```

## Template file

See `example_topic_inclusion.md` and `example_topic_exclusion.md` in this
directory for a copyable starting point.
