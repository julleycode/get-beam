# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: onboarding-canary.spec.ts >> Onboarding canary >> landing on the second poll reveals the map, city and network
- Location: e2e/onboarding-canary.spec.ts:195:7

# Error details

```
Test timeout of 60000ms exceeded.
```

```
Error: expect(locator).toBeVisible() failed

Locator: getByTestId('canary-reveal')
Expected: visible
Timeout: 30000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 30000ms
  - waiting for getByTestId('canary-reveal')

```

```yaml
- banner:
  - heading "Beam" [level=1]
  - link "Exit to dashboard":
    - /url: /dashboard
- main:
  - text: beam
  - button "exit"
  - main:
    - paragraph: listening…
    - paragraph: still listening — did the tab actually load?
    - button "skip this, just let me install"
- alert
```

```
Tearing down "context" exceeded the test timeout of 60000ms.
```