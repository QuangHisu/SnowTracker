# Server change workflow

The user requests this workflow for every server change:

1. Work on a feature branch and open a GitHub pull request targeting `main`.
2. Run Ruff lint, formatting checks, and the relevant tests before publishing.
3. Test the Render server at `https://snowtracker-j3jq.onrender.com` after the
   change is deployed. Check health, the API schema, and a representative
   coordinate-based `POST /api/v1/routes` request, plus affected endpoints.
4. Verify the changed behavior in the actual HTTP response. Distinguish local
   test results, PR/CI status, and the version currently deployed on Render.
5. Save sanitized diagnostics under the ignored `artifacts/` directory and report
   the PR URL, observed results, and remaining upstream-data limitations.

Use pull requests rather than direct pushes of server changes to `main`.
Keep `.env`, API keys, and app tokens out of commits and diagnostic output.
