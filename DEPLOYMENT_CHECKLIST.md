# Production Deployment Checklist

## Pre-Deployment (5 minutes)
- [ ] All tests passing: `pytest --cov=skald --cov-fail-under=85`
- [ ] Linting clean: `ruff check skald/ tests/`
- [ ] Type checking passes: `mypy skald/`
- [ ] Security scan clean: `bandit -r skald/`
- [ ] Demo functionality: `python examples/demo.py` runs without errors
- [ ] Dependencies up to date: `uv pip list --outdated` (none critical)

## Deployment (2 minutes)
```bash
# 1. Merge to main
git checkout main
git merge chore/repo-cleanup --no-ff
git push origin main

# 2. Create release tag
git tag -a v0.2.0 -m "Production-ready release: Repository cleanup complete

- API semantic convergence with backward compatibility
- 18% dependency reduction with security hardening  
- Comprehensive CI/CD with security scanning
- Dead code removal and quarantine system
- Executable documentation and examples
- 85% test coverage with integration testing"

git push origin v0.2.0

# 3. Verify GitHub Actions deployment
# - Check https://github.com/user/skald/actions
# - Wait for PyPI publish job completion
```

## Post-Deployment Validation (3 minutes)
- [ ] PyPI package available: `pip install skald==0.2.0` (fresh venv)
- [ ] Import works: `python -c "from skald import SurveyingProxy; print('OK')"`
- [ ] GitHub release created automatically
- [ ] CI badge shows passing status
- [ ] Package metadata correct on PyPI page

## Rollback Procedure (if needed)
```bash
# Immediate rollback
git tag -d v0.2.0
git push --delete origin v0.2.0
git reset --hard <previous-main-sha>
git push --force-with-lease origin main

# PyPI: Contact support or mark as yanked
```

## Total Time: ~10 minutes
- Pre-checks: 5 min
- Deployment: 2 min  
- Validation: 3 min

**Ready to deploy! ✅**