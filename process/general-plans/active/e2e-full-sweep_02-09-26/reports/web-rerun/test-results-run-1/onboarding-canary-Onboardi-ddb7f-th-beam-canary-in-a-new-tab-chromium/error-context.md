# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: onboarding-canary.spec.ts >> Onboarding canary >> canary_go opens getbeam.fyi with ?beam=canary in a new tab
- Location: e2e/onboarding-canary.spec.ts:177:7

# Error details

```
Test timeout of 60000ms exceeded.
```

```
Tearing down "context" exceeded the test timeout of 60000ms.
```

# Page snapshot

```yaml
- generic [ref=e2]:
  - banner [ref=e3]:
    - heading "Beam" [level=1] [ref=e4]
    - link "Exit to dashboard" [ref=e10] [cursor=pointer]:
      - /url: /dashboard
  - main [ref=e11]:
    - generic [ref=e12]:
      - generic [ref=e14]:
        - generic [ref=e15]: beam
        - button "exit" [ref=e29] [cursor=pointer]
      - main [ref=e30]
```