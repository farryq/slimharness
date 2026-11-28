Review the provided code diff (`diff.patch`) for bugs, security risks, edge cases, and regressions.

Output ONLY `<file path="review.json">...</file>` matching this JSON structure:
```json
{
  "summary": "One-sentence overall assessment",
  "approved": true,
  "findings": [
    {
      "severity": "high|medium|low",
      "file": "path/to/file.py",
      "issue": "Concise bug or risk description",
      "fix": "Concrete minimal fix suggestion"
    }
  ]
}
```
