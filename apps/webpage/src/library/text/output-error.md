### Turning off one skill fails

```text
plasma config: project 'blog' keeps every global skill (it has no skills_keep list), so one cannot be switched off alone
```

`blog` has no `skills_keep` list yet, so there is no list to remove from. Add it in `~/stack/config/projects/blog.claude.json`, then run `plasma sync blog --apply`.
