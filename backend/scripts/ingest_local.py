"""
CLI helper for administrator-controlled ingestion of large Textbook or PYQ PDFs.
Usage:
    python scripts/ingest_local.py book --file "path/to/laxmikanth.pdf" --title "Indian Polity" --edition "7th Edition"
    python scripts/ingest_local.py pyq  --file "path/to/group1_2022.pdf" --title "TNPSC Group 1 Prelims 2022" --exam "TNPSC Group 1" --year 2022
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.models import User
from app.db.session import get_session_factory, init_db
from app.services.book_ingestion import ingest_textbook_pdf
from app.services.pyq_ingestion import ingest_pyq_pdf


def main() -> None:
    parser = argparse.ArgumentParser(description="TNPSC Polity AI Admin PDF Ingestion CLI")
    sub = parser.add_subparsers(dest="kind", required=True)

    p_book = sub.add_parser("book", help="Ingest a textbook PDF")
    p_book.add_argument("--file", required=True, help="Path to PDF file")
    p_book.add_argument("--title", default="Indian Polity")
    p_book.add_argument("--author", default="M. Laxmikanth")
    p_book.add_argument("--subject", default="Indian Polity")
    p_book.add_argument("--edition", default="7th Edition")

    p_pyq = sub.add_parser("pyq", help="Ingest a PYQ question paper PDF")
    p_pyq.add_argument("--file", required=True, help="Path to PYQ PDF file")
    p_pyq.add_argument("--title", required=True)
    p_pyq.add_argument("--exam", default="TNPSC Group 1")
    p_pyq.add_argument("--stage", default="Prelims")
    p_pyq.add_argument("--year", type=int, required=True)

    args = parser.parse_args()
    pdf_path = Path(args.file)
    if not pdf_path.exists():
        print(f"Error: file not found: {pdf_path}")
        sys.exit(1)

    setup_logging(debug=False)
    init_db()
    settings = get_settings()
    db = get_session_factory()()
    try:
        admin = db.query(User).filter(User.email == settings.admin_email.lower()).first()
        if not admin:
            print("Error: admin user not seeded. Check ADMIN_EMAIL in backend/.env.")
            sys.exit(1)

        file_bytes = pdf_path.read_bytes()
        if args.kind == "book":
            doc, ver = ingest_textbook_pdf(
                db,
                file_bytes=file_bytes,
                original_filename=pdf_path.name,
                title=args.title,
                author=args.author,
                subject=args.subject,
                version_label=args.edition,
                description="Ingested via Admin CLI",
                uploaded_by=admin,
            )
            print(
                f"Book '{doc.title}' ({ver.version_label}) -> status={ver.status}, "
                f"pages={ver.page_count}, chunks={ver.chunk_count}"
            )
            if ver.error_message:
                print(f"Error details: {ver.error_message}")
        else:
            paper = ingest_pyq_pdf(
                db,
                file_bytes=file_bytes,
                original_filename=pdf_path.name,
                title=args.title,
                exam_name=args.exam,
                exam_stage=args.stage,
                exam_year=args.year,
                uploaded_by=admin,
            )
            print(
                f"PYQ Paper '{paper.title}' -> status={paper.status}, "
                f"questions={paper.total_questions}, verified={paper.verified_questions}, "
                f"flagged={paper.flagged_questions}"
            )
            if paper.error_message:
                print(f"Notes: {paper.error_message}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
