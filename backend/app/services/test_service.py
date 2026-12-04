import json
from datetime import datetime, timezone
from typing import Dict, List, Tuple, Optional
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.schemas.test import (
    TestScope,
    TestDifficulty,
    QuestionType,
    QuestionTypeConfig,
    TestConfigureRequest,
    TypeUnitAllocation,
    QuestionTypeDistribution,
    UnitTypeAllocation,
    UnitDistributionSummary,
    PlannedTopicSlot,
    TestDistributionPlan,
    TestRead,
    TestListItem,
    TestHistoryItem,
)
from app.core import test_constants


class TestService:
    @staticmethod
    def verify_subject_ownership(session: Session, subject_id: int, student_id: int) -> Subject:
        """Verifies that the subject exists and belongs to the authenticated student."""
        subject = session.get(Subject, subject_id)
        if not subject:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")
        if subject.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this subject")
        return subject

    @classmethod
    def validate_and_resolve_units(
        cls,
        session: Session,
        subject: Subject,
        req: TestConfigureRequest
    ) -> List[Unit]:
        """Validates configuration parameters and returns deterministically sorted eligible units."""
        units, _ = cls.validate_and_resolve_scope(session, subject, req)
        return units

    @classmethod
    def validate_and_resolve_scope(
        cls,
        session: Session,
        subject: Subject,
        req: TestConfigureRequest
    ) -> Tuple[List[Unit], Dict[int, List[Topic]]]:
        """Validates unit/topic scope, ownership, duplicates, and returns (eligible_units, topics_by_unit)."""
        if len(req.selected_unit_ids) != len(set(req.selected_unit_ids)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Duplicate unit IDs are not allowed in selected_unit_ids."
            )
        if len(req.selected_topic_ids) != len(set(req.selected_topic_ids)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Duplicate topic IDs are not allowed in selected_topic_ids."
            )

        all_subject_units = session.exec(
            select(Unit).where(Unit.subject_id == subject.id).order_by(Unit.order, Unit.id)
        ).all()
        unit_by_id = {u.id: u for u in all_subject_units}

        # 1. Scope, unit, and topic resolution
        eligible_topics_by_unit: Dict[int, List[Topic]] = {}
        if req.scope == TestScope.ENTIRE_SYLLABUS:
            if req.selected_topic_ids:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="selected_topic_ids cannot be provided when scope is entire_syllabus."
                )
            eligible_units = all_subject_units
            if not eligible_units:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot configure test: subject has no confirmed units in syllabus."
                )
            for u in eligible_units:
                u_topics = session.exec(
                    select(Topic).where(Topic.unit_id == u.id).order_by(Topic.order, Topic.id)
                ).all()
                if u_topics:
                    eligible_topics_by_unit[u.id] = list(u_topics)
        elif req.scope == TestScope.SELECT_UNITS:
            if not req.selected_unit_ids:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="At least one unit must be selected for unit-scoped tests."
                )

            invalid_ids = set(req.selected_unit_ids) - set(unit_by_id.keys())
            if invalid_ids:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid unit ID(s) selected: {sorted(list(invalid_ids))} do not belong to this subject."
                )
            eligible_units = [u for u in all_subject_units if u.id in set(req.selected_unit_ids)]

            if req.selected_topic_ids:
                topics = session.exec(
                    select(Topic)
                    .join(Unit, Topic.unit_id == Unit.id)
                    .where(Unit.subject_id == subject.id, Topic.id.in_(req.selected_topic_ids))
                    .order_by(Topic.order, Topic.id)
                ).all()
                found_topic_ids = {t.id for t in topics}
                invalid_topic_ids = set(req.selected_topic_ids) - found_topic_ids
                if invalid_topic_ids:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Invalid topic ID(s) selected: {sorted(list(invalid_topic_ids))} do not belong to this subject."
                    )
                selected_unit_set = set(req.selected_unit_ids)
                outside_topics = [t.id for t in topics if t.unit_id not in selected_unit_set]
                if outside_topics:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Selected topic ID(s) {sorted(outside_topics)} do not belong to selected_unit_ids."
                    )
                for t in topics:
                    eligible_topics_by_unit.setdefault(t.unit_id, []).append(t)
                empty_units = [u.id for u in eligible_units if not eligible_topics_by_unit.get(u.id)]
                if empty_units:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Selected unit(s) {empty_units} have no selected topics."
                    )
            else:
                for u in eligible_units:
                    u_topics = session.exec(
                        select(Topic).where(Topic.unit_id == u.id).order_by(Topic.order, Topic.id)
                    ).all()
                    if u_topics:
                        eligible_topics_by_unit[u.id] = list(u_topics)
        elif req.scope == TestScope.SELECT_TOPICS:
            if not req.selected_topic_ids:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="At least one topic must be selected for topic-scoped tests."
                )
            topics = session.exec(
                select(Topic)
                .join(Unit, Topic.unit_id == Unit.id)
                .where(Unit.subject_id == subject.id, Topic.id.in_(req.selected_topic_ids))
                .order_by(Topic.order, Topic.id)
            ).all()
            found_topic_ids = {t.id for t in topics}
            invalid_topic_ids = set(req.selected_topic_ids) - found_topic_ids
            if invalid_topic_ids:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid topic ID(s) selected: {sorted(list(invalid_topic_ids))} do not belong to this subject."
                )
            topic_unit_ids = {t.unit_id for t in topics}
            if req.selected_unit_ids:
                selected_unit_set = set(req.selected_unit_ids)
                if not topic_unit_ids.issubset(selected_unit_set):
                    outside = sorted(list(topic_unit_ids - selected_unit_set))
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Selected topics span unit(s) {outside} not included in selected_unit_ids."
                    )
            for t in topics:
                eligible_topics_by_unit.setdefault(t.unit_id, []).append(t)
            eligible_units = [u for u in all_subject_units if u.id in topic_unit_ids]
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid test scope: {req.scope}"
            )

        num_units = len(eligible_units)

        # 2. Time limit validation
        if not (test_constants.MIN_TIME_LIMIT_MINS <= req.time_limit_mins <= test_constants.MAX_TIME_LIMIT_MINS):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Time limit must be between {test_constants.MIN_TIME_LIMIT_MINS} "
                    f"and {test_constants.MAX_TIME_LIMIT_MINS} minutes."
                )
            )

        # 3. Question types validation
        if not req.question_types:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one question type must be selected."
            )

        seen_types = set()
        total_questions = 0
        total_marks = 0

        for qt in req.question_types:
            # Check duplicate types
            if qt.question_type in seen_types:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Duplicate question type '{qt.question_type.value}' in configuration."
                )
            seen_types.add(qt.question_type)

            # Per-type question count boundary
            if not (test_constants.MIN_QUESTIONS_PER_TYPE <= qt.question_count <= test_constants.MAX_QUESTIONS_PER_TYPE):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Question count for {qt.question_type.value} must be between "
                        f"{test_constants.MIN_QUESTIONS_PER_TYPE} and {test_constants.MAX_QUESTIONS_PER_TYPE}."
                    )
                )

            # Per-type marks boundary
            if not (test_constants.MIN_MARKS_PER_QUESTION <= qt.marks_per_question <= test_constants.MAX_MARKS_PER_QUESTION):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Marks per question for {qt.question_type.value} must be between "
                        f"{test_constants.MIN_MARKS_PER_QUESTION} and {test_constants.MAX_MARKS_PER_QUESTION}."
                    )
                )

            # Uniform coverage edge case: multi-unit test must have at least 1 question per unit for selected type
            if qt.question_count < num_units:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Question count for '{qt.question_type.value}' ({qt.question_count}) cannot be less than "
                        f"the number of selected units ({num_units}) to ensure uniform syllabus coverage."
                    )
                )

            total_questions += qt.question_count
            total_marks += (qt.question_count * qt.marks_per_question)

        # 4. Total boundaries
        if total_questions > test_constants.MAX_TOTAL_QUESTIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Total questions ({total_questions}) exceeds maximum limit ({test_constants.MAX_TOTAL_QUESTIONS})."
            )

        if total_marks > test_constants.MAX_TOTAL_MARKS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Total marks ({total_marks}) exceeds maximum limit ({test_constants.MAX_TOTAL_MARKS})."
            )

        return list(eligible_units), eligible_topics_by_unit

    @staticmethod
    def _detect_configuration_warnings(
        req: TestConfigureRequest,
        eligible_topics_by_unit: Optional[Dict[int, List[Topic]]] = None,
        all_subject_topics: Optional[List[Topic]] = None,
    ) -> List[str]:
        """Deterministically detects emphasis, coverage, and instruction-hierarchy conflicts."""
        warnings: List[str] = []
        selected_types = {qt.question_type for qt in req.question_types}
        if req.question_emphasis.value == "numerical_problem_solving" and QuestionType.NUMERICAL not in selected_types:
            warnings.append(
                "Numerical emphasis selected without dedicated Numerical questions; calculations will be woven into the selected question types."
            )

        if QuestionType.NUMERICAL in selected_types and eligible_topics_by_unit:
            all_eligible_topics = [t for ts in eligible_topics_by_unit.values() for t in ts]
            conceptual_markers = ("introduction", "architecture", "structure", "overview", "installation", "configuration", "gpio", "peripheral", "history", "features")
            calc_markers = ("interrupt", "timer", "adc", "dac", "baud", "clock", "memory", "address", "scheduling", "complexity", "knapsack", "matrix", "graph", "probability", "cache", "paging", "circuit", "voltage", "current", "numerical")
            conceptual_only = [
                t.title for t in all_eligible_topics
                if any(m in t.title.lower() for m in conceptual_markers)
                and not any(m in t.title.lower() for m in calc_markers)
            ]
            if all_eligible_topics and len(conceptual_only) > len(all_eligible_topics) / 2:
                warnings.append(
                    f"Numerical format selected for primarily conceptual/programming topic(s) ({', '.join(conceptual_only[:3])}); "
                    "consider Short/Long Answer or register/programming exercises if fewer natural calculations exist."
                )

        if eligible_topics_by_unit:
            total_topics = sum(len(v) for v in eligible_topics_by_unit.values())
            total_q = sum(qt.question_count for qt in req.question_types)
            if req.selected_topic_ids and total_q < total_topics:
                warnings.append(
                    f"Question count ({total_q}) is smaller than selected topics ({total_topics}); only {total_q} topic(s) can be covered."
                )

        if req.custom_instruction:
            from app.services.generation_planner_service import sanitize_custom_instruction
            _, instr_warnings = sanitize_custom_instruction(req.custom_instruction)
            warnings.extend(instr_warnings)

            low = req.custom_instruction.lower()
            if req.question_emphasis.value == "numerical_problem_solving" and any(
                k in low for k in ("definition only", "purely theory", "no calculations", "descriptive only")
            ):
                warnings.append(
                    "Custom instruction appears to conflict with numerical_problem_solving emphasis; structured numerical configuration takes precedence."
                )
            if all_subject_topics and eligible_topics_by_unit:
                eligible_ids = {t.id for ts in eligible_topics_by_unit.values() for t in ts}
                unselected_mentions = [
                    t.title for t in all_subject_topics
                    if t.id not in eligible_ids and len(t.title) >= 5 and t.title.lower() in low
                ]
                if unselected_mentions:
                    warnings.append(
                        f"Custom instruction mentions unselected topic(s) {unselected_mentions[:3]}; generation remains restricted to the confirmed selected scope."
                    )
        return warnings

    @staticmethod
    def calculate_distribution_plan(
        units: List[Unit],
        req: TestConfigureRequest,
        eligible_topics_by_unit: Optional[Dict[int, List[Topic]]] = None,
        warnings: Optional[List[str]] = None,
    ) -> TestDistributionPlan:
        """Deterministically distributes questions and marks across eligible units.
        
        Guarantees:
        1. Base + remainder distribution per question type.
        2. Maximum difference between unit question counts for any type is <= 1.
        3. Deterministic unit allocation based on (Unit.order, Unit.id).
        4. Derived total questions and maximum marks match per-type sums exactly.
        """
        num_units = len(units)
        by_question_type: List[QuestionTypeDistribution] = []

        # Unit tracking map: unit_id -> { total_questions, total_marks, type_breakdown }
        unit_summary_map = {
            u.id: {
                "unit": u,
                "total_questions": 0,
                "total_marks": 0,
                "breakdown": []
            }
            for u in units
        }

        derived_total_questions = 0
        derived_total_marks = 0

        for qt in req.question_types:
            q_count = qt.question_count
            marks_per_q = qt.marks_per_question
            type_total_marks = q_count * marks_per_q
            derived_total_questions += q_count
            derived_total_marks += type_total_marks

            base = q_count // num_units
            remainder = q_count % num_units

            type_allocations: List[TypeUnitAllocation] = []

            for idx, unit in enumerate(units):
                # Deterministic remainder allocation: first 'remainder' units get base + 1
                allocated_count = base + 1 if idx < remainder else base
                allocated_marks = allocated_count * marks_per_q

                type_allocations.append(
                    TypeUnitAllocation(
                        unit_id=unit.id,
                        unit_title=unit.title,
                        unit_order=unit.order,
                        question_count=allocated_count,
                        marks=allocated_marks
                    )
                )

                unit_summary_map[unit.id]["total_questions"] += allocated_count
                unit_summary_map[unit.id]["total_marks"] += allocated_marks
                unit_summary_map[unit.id]["breakdown"].append(
                    UnitTypeAllocation(
                        question_type=qt.question_type,
                        question_count=allocated_count,
                        marks_per_question=marks_per_q,
                        marks=allocated_marks
                    )
                )

            by_question_type.append(
                QuestionTypeDistribution(
                    question_type=qt.question_type,
                    question_count=q_count,
                    marks_per_question=marks_per_q,
                    total_marks=type_total_marks,
                    unit_allocations=type_allocations
                )
            )

        by_unit: List[UnitDistributionSummary] = [
            UnitDistributionSummary(
                unit_id=data["unit"].id,
                unit_title=data["unit"].title,
                unit_order=data["unit"].order,
                total_questions=data["total_questions"],
                total_marks=data["total_marks"],
                type_breakdown=data["breakdown"]
            )
            for data in unit_summary_map.values()
        ]

        planned_slots: List[PlannedTopicSlot] = []
        if eligible_topics_by_unit:
            topic_pointers: Dict[int, int] = {u.id: 0 for u in units}
            global_slot_idx = 1
            for unit_data in unit_summary_map.values():
                u_obj = unit_data["unit"]
                u_topics = eligible_topics_by_unit.get(u_obj.id, [])
                if not u_topics:
                    continue
                for tb in unit_data["breakdown"]:
                    for _ in range(tb.question_count):
                        ptr = topic_pointers[u_obj.id]
                        chosen_topic = u_topics[ptr % len(u_topics)]
                        topic_pointers[u_obj.id] = ptr + 1
                        planned_slots.append(
                            PlannedTopicSlot(
                                slot_index=global_slot_idx,
                                unit_id=u_obj.id,
                                unit_title=u_obj.title,
                                topic_id=chosen_topic.id,
                                topic_title=chosen_topic.title,
                                question_type=tb.question_type,
                                difficulty=req.difficulty,
                                marks=tb.marks_per_question,
                            )
                        )
                        global_slot_idx += 1

        return TestDistributionPlan(
            total_questions=derived_total_questions,
            total_marks=derived_total_marks,
            eligible_unit_ids=[u.id for u in units],
            selected_topic_ids=list(req.selected_topic_ids),
            by_question_type=by_question_type,
            by_unit=by_unit,
            planned_slots=planned_slots,
            warnings=list(warnings or []),
        )

    @classmethod
    def preview_test_distribution(
        cls,
        session: Session,
        subject_id: int,
        student_id: int,
        req: TestConfigureRequest
    ) -> TestDistributionPlan:
        """Validates configuration and calculates deterministic distribution + blueprint preview without persisting."""
        subject = cls.verify_subject_ownership(session, subject_id, student_id)
        units, eligible_topics_by_unit = cls.validate_and_resolve_scope(session, subject, req)
        all_subject_topics = session.exec(
            select(Topic).join(Unit, Topic.unit_id == Unit.id).where(Unit.subject_id == subject.id)
        ).all()
        warnings = cls._detect_configuration_warnings(req, eligible_topics_by_unit, list(all_subject_topics))
        return cls.calculate_distribution_plan(units, req, eligible_topics_by_unit=eligible_topics_by_unit, warnings=warnings)

    @classmethod
    def create_test_configuration(
        cls,
        session: Session,
        subject_id: int,
        student: Student,
        req: TestConfigureRequest
    ) -> TestRead:
        """Validates configuration, calculates distribution plan, and persists Test entity."""
        subject = cls.verify_subject_ownership(session, subject_id, student.id)
        units, eligible_topics_by_unit = cls.validate_and_resolve_scope(session, subject, req)
        all_subject_topics = session.exec(
            select(Topic).join(Unit, Topic.unit_id == Unit.id).where(Unit.subject_id == subject.id)
        ).all()

        # Validate question_emphasis compatibility with selected question types (Task J)
        selected_types = {qt.question_type for qt in req.question_types}
        if req.question_emphasis.value == "theory_descriptive" and selected_types == {QuestionType.NUMERICAL}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Theory and descriptive emphasis conflicts with selecting only Numerical questions. Add Short/Long Answer or MCQ, or choose Balanced/Numerical emphasis.",
            )

        from app.services.generation_planner_service import sanitize_custom_instruction
        cleaned_instr, _ = sanitize_custom_instruction(req.custom_instruction)
        persisted_req = req.model_copy(update={"custom_instruction": cleaned_instr})
        warnings = cls._detect_configuration_warnings(persisted_req, eligible_topics_by_unit, list(all_subject_topics))
        plan = cls.calculate_distribution_plan(
            units,
            persisted_req,
            eligible_topics_by_unit=eligible_topics_by_unit,
            warnings=warnings,
        )

        # Generate default title if not provided
        title = req.title.strip() if req.title and req.title.strip() else (
            f"{subject.name} - {req.difficulty.value.capitalize()} Mock Test"
        )

        test_record = Test(
            student_id=student.id,
            subject_id=subject.id,
            title=title,
            status="not_started",
            scope=req.scope.value,
            difficulty=req.difficulty.value,
            time_limit_mins=req.time_limit_mins,
            total_questions=plan.total_questions,
            total_marks=plan.total_marks,
            question_emphasis=req.question_emphasis.value,
            custom_instruction=cleaned_instr,
            grounding_mode=getattr(req, "grounding_mode", "syllabus_only") or "syllabus_only",
            selected_material_ids_json=json.dumps(req.selected_material_ids) if getattr(req, "selected_material_ids", None) is not None else None,
            configuration_json=persisted_req.model_dump_json(),
            distribution_plan_json=plan.model_dump_json(),
        )

        session.add(test_record)
        session.commit()
        session.refresh(test_record)

        return cls._to_read_schema(test_record, warnings=warnings)

    @classmethod
    def list_tests_for_subject(
        cls,
        session: Session,
        subject_id: int,
        student_id: int,
        include_archived: bool = False
    ) -> List[TestListItem]:
        """Lists active configured tests for a subject owned by the authenticated student."""
        cls.verify_subject_ownership(session, subject_id, student_id)
        query = select(Test).where(
            Test.subject_id == subject_id,
            Test.student_id == student_id
        )
        if not include_archived:
            query = query.where(Test.is_archived == False)
        statement = query.order_by(Test.created_at.desc())
        tests = session.exec(statement).all()

        items = []
        for t in tests:
            att_stmt = select(ExamAttempt).where(
                ExamAttempt.test_id == t.id,
                ExamAttempt.student_id == student_id
            ).order_by(ExamAttempt.started_at.desc())
            attempt = session.exec(att_stmt).first()

            obtained_marks = None
            percentage = None
            att_id = None
            att_status = None

            if attempt:
                att_id = attempt.id
                att_status = attempt.status
                eval_stmt = select(EvaluationResult).where(
                    EvaluationResult.attempt_id == attempt.id
                )
                eval_res = session.exec(eval_stmt).first()
                if eval_res:
                    obtained_marks = eval_res.obtained_marks
                    percentage = eval_res.percentage

            items.append(
                TestListItem(
                    id=t.id,
                    subject_id=t.subject_id,
                    title=t.title,
                    status=t.status,
                    generation_status=t.generation_status,
                    scope=t.scope,
                    difficulty=t.difficulty,
                    time_limit_mins=t.time_limit_mins,
                    total_questions=t.total_questions,
                    total_marks=t.total_marks,
                    created_at=t.created_at,
                    is_archived=t.is_archived,
                    attempt_id=att_id,
                    attempt_status=att_status,
                    obtained_marks=obtained_marks,
                    percentage=percentage,
                )
            )
        return items

    @classmethod
    def get_test_by_id(
        cls,
        session: Session,
        test_id: int,
        student_id: int
    ) -> TestRead:
        """Retrieves a single test with full configuration and distribution plan."""
        test_record = session.get(Test, test_id)
        if not test_record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found")
        if test_record.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this test")
        return cls._to_read_schema(test_record)

    @classmethod
    def delete_test(
        cls,
        session: Session,
        test_id: int,
        student_id: int
    ) -> dict:
        """Deletes an unattempted test, or archives a test with historical attempts to preserve academic records."""
        test_record = session.get(Test, test_id)
        if not test_record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found")
        if test_record.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this test")

        attempts = session.exec(
            select(ExamAttempt).where(ExamAttempt.test_id == test_id)
        ).all()

        if attempts:
            test_record.is_archived = True
            session.add(test_record)
            session.commit()
            return {"ok": True, "message": "Test has past attempts; archived from active library to preserve history.", "archived": True}
        else:
            session.delete(test_record)
            session.commit()
            return {"ok": True, "message": "Test deleted successfully.", "archived": False}

    @classmethod
    def list_test_history(
        cls,
        session: Session,
        subject_id: int,
        student_id: int
    ) -> List[TestHistoryItem]:
        """Lists all historical attempts and exam evaluations for a subject."""
        cls.verify_subject_ownership(session, subject_id, student_id)
        statement = (
            select(ExamAttempt, Test)
            .join(Test, ExamAttempt.test_id == Test.id)
            .where(
                Test.subject_id == subject_id,
                ExamAttempt.student_id == student_id
            )
            .order_by(ExamAttempt.started_at.desc())
        )
        rows = session.exec(statement).all()

        history_items = []
        for attempt, test in rows:
            eval_stmt = select(EvaluationResult).where(
                EvaluationResult.attempt_id == attempt.id
            )
            eval_res = session.exec(eval_stmt).first()

            obtained = eval_res.obtained_marks if eval_res else None
            pct = eval_res.percentage if eval_res else None
            eval_status = eval_res.evaluation_status if eval_res else attempt.evaluation_status

            correct_count = None
            partial_count = None
            incorrect_count = None

            if eval_res:
                q_evals = session.exec(
                    select(QuestionEvaluation).where(
                        QuestionEvaluation.evaluation_result_id == eval_res.id
                    )
                ).all()
                correct_count = sum(1 for q in q_evals if q.outcome == "correct")
                partial_count = sum(1 for q in q_evals if q.outcome == "partial")
                incorrect_count = sum(1 for q in q_evals if q.outcome in ("incorrect", "unanswered"))

            time_taken = None
            if attempt.submitted_at and attempt.started_at:
                raw_diff = (attempt.submitted_at - attempt.started_at).total_seconds()
                time_taken = max(0, int(raw_diff - attempt.accumulated_paused_seconds))

            sub_mode = (
                "auto_submitted" if attempt.status == "auto_submitted"
                else "manual" if attempt.status == "submitted"
                else "in_progress"
            )

            history_items.append(
                TestHistoryItem(
                    attempt_id=attempt.id,
                    test_id=test.id,
                    test_title=test.title,
                    subject_id=subject_id,
                    difficulty=test.difficulty,
                    scope=test.scope,
                    status=attempt.status,
                    submission_mode=sub_mode,
                    total_questions=test.total_questions,
                    total_marks=test.total_marks,
                    time_limit_mins=test.time_limit_mins,
                    started_at=attempt.started_at,
                    submitted_at=attempt.submitted_at,
                    time_taken_seconds=time_taken,
                    obtained_marks=obtained,
                    percentage=pct,
                    evaluation_status=eval_status,
                    correct_count=correct_count,
                    partial_count=partial_count,
                    incorrect_count=incorrect_count,
                )
            )
        return history_items

    @staticmethod
    def _to_read_schema(test_record: Test, warnings: Optional[List[str]] = None) -> TestRead:
        config_dict = json.loads(test_record.configuration_json)
        plan_dict = json.loads(test_record.distribution_plan_json)
        cfg = TestConfigureRequest.model_validate(config_dict)
        emphasis_val = getattr(test_record, "question_emphasis", None) or cfg.question_emphasis.value
        instr_val = getattr(test_record, "custom_instruction", None)
        if instr_val is None:
            instr_val = cfg.custom_instruction
        from app.services.grounding_service import parse_json_list
        return TestRead(
            id=test_record.id,
            student_id=test_record.student_id,
            subject_id=test_record.subject_id,
            title=test_record.title,
            status=test_record.status,
            generation_status=test_record.generation_status,
            scope=test_record.scope,
            difficulty=test_record.difficulty,
            time_limit_mins=test_record.time_limit_mins,
            total_questions=test_record.total_questions,
            total_marks=test_record.total_marks,
            grounding_mode=getattr(test_record, "grounding_mode", "syllabus_only"),
            selected_material_ids=parse_json_list(getattr(test_record, "selected_material_ids_json", None)),
            citations=parse_json_list(getattr(test_record, "citations_json", None)),
            grounding_warnings=parse_json_list(getattr(test_record, "grounding_warnings_json", None)),
            question_emphasis=emphasis_val,
            custom_instruction=instr_val,
            customization_warnings=warnings or [],
            configuration=cfg,
            distribution_plan=TestDistributionPlan.model_validate(plan_dict),
            created_at=test_record.created_at,
            updated_at=test_record.updated_at,
        )
