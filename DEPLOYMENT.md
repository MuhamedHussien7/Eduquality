# Production deployment

Production configuration is validated automatically by the isolated QA branch workflows.

The regular `docker-compose.yml` remains the local development stack. Production uses the separate `docker-compose.production.yml` file and production-only Dockerfiles.

## Required deployment setup

1. Provision a server and configure a domain with valid TLS certificates at the host reverse proxy or load balancer.
2. Create a deployment-only `.env` file. Never commit it. Set:
   - `APP_ENV=production`
   - A unique `SECRET_KEY` with at least 32 characters.
   - A strong, unique `POSTGRES_PASSWORD`.
   - `CORS_ORIGINS=https://your-frontend-domain`
   - `ALLOWED_HOSTS=your-frontend-domain`
   - `FRONTEND_BASE_URL=https://your-frontend-domain`
   - Google OAuth credentials and `GOOGLE_REDIRECT_URI=https://your-api-domain/api/v1/auth/google/callback` only if Google login will be enabled. Both Google credentials must be supplied together.
   - Resend API key and verified sender address when invitation email delivery is enabled.
3. Point the TLS reverse proxy to `http://127.0.0.1:8080`. The production Compose file binds the web container to loopback by default, so it is not directly exposed to the public network.
4. Start the stack with:

   ```bash
   docker compose -f docker-compose.production.yml up -d --build
   ```

5. Verify the HTTPS site, login, invitation email delivery, enabled OAuth callback, and database health before accepting users.

## Security notes

- Do not expose PostgreSQL or the API port publicly. The production Compose network keeps both internal.
- Terminate TLS at the reverse proxy/load balancer and enable HSTS there. Do not publish the container's HTTP port directly to the internet.
- Use a secret manager or protected deployment environment for production secrets. Rotate any credential that may have been exposed previously.
- Back up PostgreSQL and test restoring a backup before production launch.
- The current bearer-token frontend still stores its access token in browser local storage. Moving to HttpOnly cookies requires a coordinated backend/frontend authentication migration with CSRF protection; it is not silently changed by this deployment hardening.
- The IP-based login limits are per API process. For multi-instance deployments, configure equivalent rate limiting at the edge or use a shared rate-limit backend.
