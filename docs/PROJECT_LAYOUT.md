# GETMAN Project Organization

Project root:
    /home/clouldlmt/getman

Application:
    backend/
    frontend/
    services/
    config/
    tests/

Development:
    development/
    development/pointers/
    scripts/
    migrations/

Evidence:
    audits/
    documentation/

Release management:
    releases/
    backups/
    archive/

Rules:

1. Keep new GETMAN project artifacts inside the project root.
2. Use versioned development workspaces.
3. Preserve verified historical evidence.
4. Maintain SHA256 integrity manifests.
5. Do not overwrite verified candidates without versioning.
6. Preserve existing compatibility paths during consolidation.
7. Do not relocate active runtime dependencies blindly.
8. Keep managed MySQL storage in its configured location.
9. Keep system-managed SSL certificates in their required locations.
10. Do not modify GASMAN, DATA_LOGGER or Medlynk2.0.
11. Production deployment requires explicit authorization.
12. Keep credentials and backups outside public web document roots.
13. Isolated database workspaces require separate safety verification.
14. Existing home-directory pointers remain authoritative
    until centralized pointer migration is verified.
