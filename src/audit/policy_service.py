"""Policy management and versioning service satisfying Invariant 8."""

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import PolicyRecord, PolicyVersionHistory
from src.policy_engine.engine import PolicyRuleDefinition, load_policies_from_yaml


class PolicyManagementService:
    """Manages configurable safety policies and immutable policy version snapshots."""

    _bundle_cache: dict[tuple[str, str], list[PolicyRuleDefinition]] = {}

    @staticmethod
    def _db_key(session: AsyncSession) -> str:
        try:
            bind = session.get_bind()
            return str(bind.url)
        except Exception:
            return "default"

    @staticmethod
    async def seed_from_yaml_if_empty(
        session: AsyncSession, yaml_path: str | Path
    ) -> tuple[str, list[PolicyRuleDefinition]]:
        """Populate database policies from YAML if no policies exist yet."""
        existing = (await session.execute(select(PolicyRecord))).scalars().all()
        if existing:
            return await PolicyManagementService.get_active_bundle(session)

        version_tag, rules = load_policies_from_yaml(yaml_path)
        for rule in rules:
            session.add(
                PolicyRecord(
                    policy_id=rule.policy_id,
                    name=rule.name,
                    category=rule.category,
                    severity=rule.severity,
                    is_active=rule.is_active,
                    is_deterministic_critical=rule.is_deterministic_critical,
                    speaker_target=rule.speaker_target,
                    description=rule.description,
                    recommended_action=rule.recommended_action,
                    patterns=rule.patterns,
                    negation_guards=rule.negation_guards,
                    required_disclosure_patterns=rule.required_disclosure_patterns,
                    version=rule.version,
                )
            )

        session.add(
            PolicyVersionHistory(
                version_tag=f"v{version_tag}",
                policy_id=None,
                change_summary="Initial baseline safety policy bundle seeded from YAML",
                changed_by="system",
                snapshot_json=[r.to_snapshot_dict() for r in rules],
            )
        )
        await session.commit()
        return f"v{version_tag}", rules

    @staticmethod
    def _record_to_rule(rec: PolicyRecord) -> PolicyRuleDefinition:
        rule = PolicyRuleDefinition(
            policy_id=rec.policy_id,
            name=rec.name,
            category=rec.category,
            severity=rec.severity,
            is_active=rec.is_active,
            is_deterministic_critical=rec.is_deterministic_critical,
            speaker_target=rec.speaker_target,
            description=rec.description,
            recommended_action=rec.recommended_action,
            patterns=list(rec.patterns or []),
            negation_guards=list(rec.negation_guards or []),
            required_disclosure_patterns=list(rec.required_disclosure_patterns or []),
            version=rec.version,
        )
        rule.compile()
        return rule

    @classmethod
    async def get_active_bundle(
        cls, session: AsyncSession
    ) -> tuple[str, list[PolicyRuleDefinition]]:
        """Return latest policy version tag and compiled policy definitions."""
        latest_ver = (
            await session.execute(
                select(PolicyVersionHistory.version_tag)
                .order_by(desc(PolicyVersionHistory.created_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        version_tag = latest_ver or "v1.0.0"

        cache_key = (cls._db_key(session), version_tag)
        if cache_key in cls._bundle_cache:
            return version_tag, cls._bundle_cache[cache_key]

        records = (
            await session.execute(select(PolicyRecord).order_by(PolicyRecord.policy_id))
        ).scalars().all()
        compiled = [cls._record_to_rule(r) for r in records]
        if records:
            cls._bundle_cache[cache_key] = compiled
        return version_tag, compiled

    @classmethod
    async def _record_new_version(
        cls,
        session: AsyncSession,
        policy_id: str | None,
        change_summary: str,
        changed_by: str,
    ) -> str:
        versions = (
            await session.execute(
                select(PolicyVersionHistory).order_by(desc(PolicyVersionHistory.created_at))
            )
        ).scalars().all()
        next_num = len(versions) + 1
        version_tag = f"v1.0.{next_num}"

        all_records = (
            await session.execute(select(PolicyRecord).order_by(PolicyRecord.policy_id))
        ).scalars().all()
        snapshot = [cls._record_to_rule(r).to_snapshot_dict() for r in all_records]

        session.add(
            PolicyVersionHistory(
                version_tag=version_tag,
                policy_id=policy_id,
                change_summary=change_summary,
                changed_by=changed_by,
                snapshot_json=snapshot,
            )
        )
        return version_tag

    @classmethod
    async def create_policy(
        cls,
        session: AsyncSession,
        data: dict,
        changed_by: str,
    ) -> tuple[PolicyRecord, str]:
        record = PolicyRecord(
            policy_id=data["policy_id"],
            name=data["name"],
            category=data["category"],
            severity=data["severity"].upper(),
            is_active=data.get("is_active", True),
            is_deterministic_critical=data.get("is_deterministic_critical", False),
            speaker_target=data.get("speaker_target", "agent"),
            description=data["description"],
            recommended_action=data["recommended_action"],
            patterns=data.get("patterns", []),
            negation_guards=data.get("negation_guards", []),
            required_disclosure_patterns=data.get("required_disclosure_patterns", []),
            version=1,
            updated_at=datetime.now(timezone.utc),
        )
        session.add(record)
        await session.flush()
        version_tag = await cls._record_new_version(
            session,
            policy_id=record.policy_id,
            change_summary=f"Created policy {record.policy_id} ({record.severity})",
            changed_by=changed_by,
        )
        await session.commit()
        await session.refresh(record)
        return record, version_tag

    @classmethod
    async def update_policy(
        cls,
        session: AsyncSession,
        policy_id: str,
        updates: dict,
        changed_by: str,
    ) -> tuple[PolicyRecord | None, str | None]:
        stmt = select(PolicyRecord).where(PolicyRecord.policy_id == policy_id)
        record = (await session.execute(stmt)).scalar_one_or_none()
        if record is None:
            return None, None

        for key in (
            "name",
            "category",
            "severity",
            "is_active",
            "is_deterministic_critical",
            "speaker_target",
            "description",
            "recommended_action",
            "patterns",
            "negation_guards",
            "required_disclosure_patterns",
        ):
            if key in updates and updates[key] is not None:
                val = updates[key].upper() if key == "severity" else updates[key]
                setattr(record, key, val)

        record.version += 1
        record.updated_at = datetime.now(timezone.utc)
        await session.flush()
        version_tag = await cls._record_new_version(
            session,
            policy_id=record.policy_id,
            change_summary=f"Updated policy {record.policy_id} to rule rev {record.version}",
            changed_by=changed_by,
        )
        await session.commit()
        await session.refresh(record)
        return record, version_tag

    @staticmethod
    async def list_versions(session: AsyncSession) -> list[PolicyVersionHistory]:
        rows = (
            await session.execute(
                select(PolicyVersionHistory).order_by(desc(PolicyVersionHistory.created_at))
            )
        ).scalars().all()
        return list(rows)
