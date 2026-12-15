# Cloudflare deployment

The live app at https://jev-madness.pages.dev/ does not use a tunnel. The browser handles extraction, image resizing, seeded pairings, ranking and bracket rendering. The Pages Function validates the batch, constructs the fixed Jev questions and sends them to TypeSafe. It never returns the API key. Different image decoders may produce slightly different crop boundaries or item numbers.

## Rebuild

Run from this folder with Python 3, Wrangler 4 and Node 22+.

```sh
python3 build.py
node --experimental-sqlite test.mjs
npx wrangler@4 pages deploy public --project-name jev-madness --branch main
```

The Pages production branch name is main. The deployment sources live on the web Git branch. Only deploy the generated public folder. The build reuses ../index.html and generates the script security hash. No Python runtime is needed after deployment.

## Configuration

Use the existing DB binding in wrangler.toml for updates. A fresh installation needs its own D1 database, schema.sql, and encrypted production Pages secrets JEV_KEY and VISITOR_SALT (base64 of 32 random bytes). Replace the hostname in worker.js and the project and database details in wrangler.toml for a separate installation. Production API calls are restricted to the configured hostname. Never put secrets in the frontend or version control.

The counter is shared, with no automatic reset. One database operation reserves a slot before dispatch, with 100 total attempts and five per network per rolling hour. Failures after reservation still count. D1 stores timestamps and keyed hashes of network addresses. Images and scores are not written to D1. The service relies on the Jev API and Cloudflare service limits. Use non-sensitive images.
