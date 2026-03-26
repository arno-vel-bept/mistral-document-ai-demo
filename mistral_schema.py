from inspect import cleandoc

from pydantic import BaseModel, Field


class TaskData(BaseModel):
    """Data for an impact analysis for a task."""

    name: str = Field(
        ...,
        description="The name of the task. Typically no longer than a sentence, describing a self-contained unit of work.",
    )
    time_allocation: int = Field(
        ...,
        description="The time allocation for the task. This is an integer representing the proportion of time allocated to the task within the job. The total time allocation for all tasks in a job should be 100.",
    )


class JobPosting(BaseModel):
    """Information about a job posting."""

    title: str = Field(
        ...,
        description="The job title. A job title is a title that is used to describe a person's occupation or profession.",
    )
    description: str = Field(
        ...,
        description="The high-level job description. Covers high level information about the team the candidate will join, what the company does, and the customers they will interact with.",
    )
    tasks: list[TaskData] = Field(
        ...,
        description="The breakdown of all the tasks that are expected to be performed on the job, and their relative time allocation",
    )
    fte: float = Field(
        default=1.0,
        description="The amount of full-time equivalent jobs with the same title, if provided. A single position means FTE=1, a part-time job is 0.5, and having multiple employees means FTE>1.",
    )


# Document Annotation response format
class Document(BaseModel):
    language: str = Field(..., description="The language of the document.")
    job_titles: list[str] = Field(
        ...,
        description="List of job titles found in the document. A job title is a title that is used to describe a person's occupation or profession.",
        title="Job_Titles",
    )
    job_contents: list[str] = Field(
        ...,
        description=cleandoc(
            """List of job information found for each job title in the document.
        Contents can be anything from expected skills, human qualities,
        tasks one should perform on the job, compensation, location, etc.
        For each job title, there should be a job content entry.
        """,
        ),
    )


# Document Annotation response format
class DocumentWithJobPostings(BaseModel):
    language: str = Field(..., description="The language of the document.")
    jobs: list[JobPosting] = Field(
        ...,
        description="All the jobs that can be found in the document, along with all the related metadata.",
    )
