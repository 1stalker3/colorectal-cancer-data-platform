## Summary

<!-- Briefly describe what this PR changes and why. -->

## Related issue

<!-- Link related issue, if applicable. -->

Closes #

## Change type

- [ ] Bug fix
- [ ] New feature
- [ ] Refactoring
- [ ] Database migration
- [ ] Tests
- [ ] Documentation
- [ ] CI/CD or infrastructure
- [ ] Security improvement

## Implementation details

<!-- Describe the main implementation decisions. -->

## Testing

- [ ] Relevant pytest tests added or updated.
- [ ] All relevant tests pass locally.
- [ ] Ruff lint passes (`ruff check .`).
- [ ] Ruff formatting passes (`ruff format --check .`).
- [ ] Branch coverage is 100% for the configured ingestion modules.
- [ ] No production database was accessed during testing.
- [ ] PostgreSQL 17 migrations and regression tests pass, if applicable.

## Database changes

- [ ] No database changes.
- [ ] SQL migrations are included and reviewed.
- [ ] Migrations are safe to apply and have a rollback strategy.
- [ ] Schema changes are compatible with existing ingestion code.
- [ ] Tests use isolated test databases or mocks, never production data.

## Security

- [ ] No credentials, tokens, passwords, or private keys are committed.
- [ ] No sensitive data is exposed in logs or error messages.
- [ ] Dependencies were reviewed for known vulnerabilities.
- [ ] Input validation and error handling were considered.
- [ ] No unintended permissions or security settings were weakened.

## Compatibility and reliability

- [ ] Python 3.11 compatibility is preserved.
- [ ] Python 3.12 compatibility is preserved.
- [ ] Python 3.13 compatibility is preserved.
- [ ] Python 3.14 compatibility is preserved.
- [ ] Existing GDC ingestion behavior is preserved unless explicitly changed.
- [ ] Error handling and retry behavior were considered.

## Documentation

- [ ] Documentation updated, if needed.
- [ ] Configuration examples updated, if needed.
- [ ] No documentation changes required.

## CI checks

- [ ] PostgreSQL 17 migrations and regression tests
- [ ] Python 3.11 lint, tests and coverage
- [ ] Python 3.12 lint, tests and coverage
- [ ] Python 3.13 lint, tests and coverage
- [ ] Python 3.14 lint, tests and coverage
- [ ] Python dependency security audit
- [ ] CodeQL Security Analysis

## Final review

- [ ] Changes are limited to the intended scope.
- [ ] No temporary files, debug code, or generated artifacts are included.
- [ ] The PR is ready for review and merge.
