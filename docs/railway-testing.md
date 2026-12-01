# Railway phone testing

The Android frontend ships inside an EAS-built APK. Railway hosts the API and
workers, not a separately deployed phone frontend. Neon and Drive remain the
metadata and media stores. No APK has been built or service deployed yet.

## Setup after club-account signup

1. Confirm Railway full trial networking and remaining credit. Do not select a
   paid plan. The trial can stop before 30 days if credit runs out.
2. Create a project from this repository, branch main, root directory `/`.
   The root Dockerfile includes both backend and face_recognition. Use one
   replica only and disable sleeping during test sessions.
3. Add a persistent volume mounted at `/app/backend/.local`. API and face worker
   intentionally run in one container and share query photos and Drive OAuth
   credentials. Do not create a separate face service without shared storage.
4. Add Redis and reference its private URL as `PIXEL_CACHE_URL`. Keep Redis
   private. Do not add a second PostgreSQL database; use Neon.
5. Generate a public API domain. Set health check `/health/` and allow sufficient
   startup time for model loading and migrations.
6. Enter the secret variables in Railway, never in Git or chat: fresh random
   DJANGO_SECRET_KEY, pooled DATABASE_URL, direct DATABASE_DIRECT_URL, Google
   client credentials and email API settings. Configure DEBUG=false, exact allowed
   API host, HTTPS BACKEND_URL/FRONTEND_URL/CORS_ALLOWED_ORIGINS and the trusted
   HTTPS proxy setting after verifying Railway ingress. Keep proxy count 0 until
   forwarded client-address handling is verified. For an Android-only test,
   FRONTEND_URL can use the same API origin; a browser frontend is not hosted.
7. Set FACE_WORKER_NODE_ID to a new Railway-only identifier. Railway Trial blocks
   outbound SMTP: use EMAIL_BACKEND=apps.accounts.email_backend.EmailBackend,
   a private BREVO_API_KEY, and a verified DEFAULT_FROM_EMAIL sender. Provider
   approval and any required college-domain DNS authentication must be completed
   before email delivery is considered working. Enable PIXEL_PUSH_ENABLED only
   when push credentials are configured.
8. Register the hosted Google callback and reconnect Drive from the hosted admin
   session. Existing local Drive OAuth files are not in the container image.
   Service-account reads, if used, require a securely mounted JSON credential
   and GOOGLE_DRIVE_CREDENTIALS_FILE pointing to it.
9. Set EAS preview EXPO_PUBLIC_API_URL to the HTTPS API origin. Verify Firebase
   client file and club-owned Expo FCM V1 credentials. Then run EAS preview APK
   build; install its download on five test phones.

## Acceptance

Check actual memory usage: trial and free limits may not fit OpenCV plus all
workers. Verify Linux container startup before claiming deployment success.
Persistent storage also consumes credit. Pause the whole app between test
sessions; polling workers otherwise consume credit while no phones are active.
Run migrations once per single-replica start, and back up Neon before deploying.
Use test accounts. Verify login, original media, background search, notifications,
logout and a restart before inviting testers. Account verification, SMTP access,
Drive authorization, EAS build quota and APK delivery are external setup steps.
