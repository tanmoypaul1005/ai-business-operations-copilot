# Deployment

## Vercel
`vercel.json` holds the configuration. Set the variables from `.env.example` in Project Settings.
Local disk uploads do not work there: use `STORAGE_BACKEND=cloudinary` or `s3`, and keep `TASKS_INLINE=true`.

## Docker
`docker compose up --build` starts the web app, API, worker, MongoDB, Redis and Qdrant on localhost.
For production set `ENVIRONMENT=production`, a random `SECRET_KEY` of 32+ characters and `WEB_URL`,
and put an HTTPS reverse proxy in front.

## Before going public
- Guests use the server's AI keys: set spending limits with the provider.
- Configure SMTP to send verification, reset and invitation email.
- Old guest workspaces are not deleted automatically.
