# app/api/routes/onboarding.py
from fastapi import APIRouter
from app.models.onboarding import OnboardingSeedResponse, CurriculumSchema, ClassLevelSchema, ClassSubjectSchema

router = APIRouter(prefix="/onboarding", tags=["Onboarding"])

@router.get("/seed-data", response_model=OnboardingSeedResponse)
async def get_onboarding_seed_data():
    # This data can later come from DB or Admin Panel
    curricula = [
        CurriculumSchema(id=1, name="CBC"),
        CurriculumSchema(id=2, name="8-4-4"),
    ]

    class_levels = [
        # CBC: Grades 1-9
        *[ClassLevelSchema(id=i, name=f"Grade {i}", curriculumId=1) for i in range(1, 10)],
        # 8-4-4: Forms 1-4
        *[ClassLevelSchema(id=100+i, name=f"Form {i}", curriculumId=2) for i in range(1, 5)],
    ]

    # Example subjects; these can come from DB
    class_subjects = []
    subject_id_counter = 1
    class_subject_id = 1

    cbc_subjects = [
        "English", "Kiswahili", "Mathematics", "Integrated Science",
        "Social Studies", "Religious Education", "Creative Arts",
        "Physical Education", "Life Skills", "Pre-Technical Studies", "Computer Studies"
    ]

    # CBC Subjects
    for level in class_levels:
        if level.curriculumId == 1:
            for sub in cbc_subjects:
                class_subjects.append(
                    ClassSubjectSchema(
                        id=class_subject_id,
                        subjectId=subject_id_counter,
                        subjectName=sub,
                        classLevelId=level.id
                    )
                )
                class_subject_id += 1
                subject_id_counter += 1

    # 8-4-4 subjects (example)
    subjects844_by_form = {
        "Form 1": ["Mathematics", "English", "Kiswahili", "Biology", "Geography", "History", "CRE", "Physics", "Chemistry", "Business Studies", "Computer Studies", "Agriculture"],
        "Form 2": ["Mathematics", "English", "Kiswahili", "Biology", "Geography", "History", "CRE", "Physics", "Chemistry", "Business Studies", "Computer Studies", "Agriculture"],
        "Form 3": ["Mathematics", "English", "Kiswahili", "Biology", "Geography", "History", "CRE", "Physics", "Chemistry", "Business Studies", "Agriculture", "Computer Studies"],
        "Form 4": ["Mathematics", "English", "Kiswahili", "Biology", "Geography", "History", "CRE", "Physics", "Chemistry", "Business Studies", "Agriculture", "Computer Studies"]
    }

    for level in class_levels:
        if level.curriculumId == 2:
            subjects = subjects844_by_form.get(level.name, [])
            for sub in subjects:
                class_subjects.append(
                    ClassSubjectSchema(
                        id=class_subject_id,
                        subjectId=subject_id_counter,
                        subjectName=sub,
                        classLevelId=level.id
                    )
                )
                class_subject_id += 1
                subject_id_counter += 1

    return OnboardingSeedResponse(
        curricula=curricula,
        class_levels=class_levels,
        class_subjects=class_subjects
    )
