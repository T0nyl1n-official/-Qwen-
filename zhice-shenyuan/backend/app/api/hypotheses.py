"""假设路由。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.tables import Evidence, Hypothesis
from app.schemas.evidence import EvidenceOut
from app.schemas.hypothesis import HypothesisOut, HypothesisScoreOut
from app.services.scorer import get_scorer

router = APIRouter()


@router.get("/{task_id}/hypotheses", response_model=list[HypothesisOut])
async def list_hypotheses(task_id: str, db: Session = Depends(get_db)):
    """返回任务的候选科学假设列表。"""
    stmt = (
        select(Hypothesis)
        .where(Hypothesis.task_id == task_id)
        .order_by(Hypothesis.version.desc())
    )
    return db.execute(stmt).scalars().all()

@router.get("/{task_id}/hypotheses/latest", response_model=HypothesisOut)
async def get_latest_hypothesis(task_id: str, db: Session = Depends(get_db)):
    """返回任务的最新假设。"""
    stmt = (
        select(Hypothesis)
        .where(
            Hypothesis.task_id == task_id,
            Hypothesis.is_latest.is_(True),
        )
        .order_by(Hypothesis.version.desc())
        .limit(1)
    )
    hyp = db.execute(stmt).scalar_one_or_none()
    if hyp is None:
        raise HTTPException(status_code=404, detail="暂无假设")
    return hyp


@router.get("/{task_id}/hypotheses/{hypothesis_id}", response_model=HypothesisOut)
async def get_hypothesis(hypothesis_id: str, db: Session = Depends(get_db)):
    """返回单个假设详情。"""
    hyp = db.get(Hypothesis, hypothesis_id)
    if hyp is None:
        raise HTTPException(status_code=404, detail="假设不存在")
    return hyp


@router.delete("/{task_id}/hypotheses/{hypothesis_id}")
async def delete_hypothesis(hypothesis_id: str, db: Session = Depends(get_db)):
    """删除指定版本的假设（用于清理旧版本）。

    注意：Report 和 FeedbackRecord 表有外键引用 hypothesis_id，
    删除前需先清理引用关系。
    """
    hyp = db.get(Hypothesis, hypothesis_id)
    if hyp is None:
        raise HTTPException(status_code=404, detail="假设不存在")
    if hyp.is_latest:
        raise HTTPException(status_code=400, detail="不能删除当前最新版本")

    # 清理外键引用
    from app.models.tables import FeedbackRecord, Report

    # 将引用该假设的 Report 的 hypothesis_id 置空（理论上不会执行到，因为非最新版无报告）
    db.query(Report).filter(Report.hypothesis_id == hypothesis_id).delete()
    # 将 FeedbackRecord 的 new_hypothesis_id 置空
    db.query(FeedbackRecord).filter(
        FeedbackRecord.new_hypothesis_id == hypothesis_id
    ).delete()

    db.delete(hyp)
    db.commit()
    return {"detail": "假设已删除", "hypothesis_id": hypothesis_id}


@router.post("/{task_id}/score", response_model=HypothesisScoreOut)
async def score_hypothesis(task_id: str, db: Session = Depends(get_db)):
    """对最新假设进行 4 维度评分（创新性/可验证性/证据强度/应用潜力）。

    评分结果写回 Hypothesis.scores，并返回评分详情。
    若任务流程中已自动评分，此接口可重新触发评分。
    """
    stmt = (
        select(Hypothesis)
        .where(
            Hypothesis.task_id == task_id,
            Hypothesis.is_latest.is_(True),
        )
        .order_by(Hypothesis.version.desc())
        .limit(1)
    )
    hyp = db.execute(stmt).scalar_one_or_none()
    if hyp is None:
        raise HTTPException(status_code=404, detail="暂无假设，无法评分")

    scorer = get_scorer()
    scores = await scorer.score(hyp, db)
    return scores


@router.get("/{task_id}/evidence", response_model=list[EvidenceOut])
async def list_evidence(task_id: str, db: Session = Depends(get_db)):
    """返回任务的证据链。"""
    stmt = (
        select(Evidence)
        .where(Evidence.task_id == task_id)
        .order_by(Evidence.confidence.desc())
    )
    return db.execute(stmt).scalars().all()
