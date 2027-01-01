"""Synthetic sample financial report PDF generator for reproducible RAG evaluation.

NOTE: All figures in these generated PDFs are SYNTHETIC DEMO DATA created strictly
for software testing and RAG retrieval evaluation — NOT real audited financials.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any

import pymupdf as fitz  # PyMuPDF


SAMPLE_DOCUMENTS: List[Dict[str, Any]] = [
    {
        "filename": "acme_it_annual_report_fy2025.pdf",
        "title": "Acme IT Services Annual Report FY2025 (Synthetic Demo)",
        "company": "Acme IT Services",
        "ticker": "ACMEIT.NS",
        "financial_year": "FY2025",
        "doc_type": "annual_report",
        "pages": [
            (
                "Acme IT Services Limited — Annual Report FY2025 (SYNTHETIC SAMPLE DATA)\n\n"
                "Executive Financial Highlights\n"
                "For the financial year ended March 31, 2025 (FY2025), Acme IT Services delivered "
                "consolidated revenue of ₹24,500 crore, representing a year-over-year increase of 9.4% "
                "compared to ₹22,400 crore in FY2024. Constant currency revenue growth stood at 8.1%.\n\n"
                "Operating profit (EBIT) reached ₹5,880 crore with an operating margin of 24.0%, "
                "expanding 60 basis points from 23.4% in FY2024. Net profit after tax was ₹4,620 crore, "
                "up 10.5% YoY. Diluted earnings per share (EPS) stood at ₹126.40."
            ),
            (
                "Segment Performance and Geographic Mix — FY2025\n\n"
                "Banking, Financial Services and Insurance (BFSI) contributed 34% of total revenue "
                "at ₹8,330 crore, growing 7.2% YoY. Retail and Consumer Goods accounted for 18% of "
                "revenue (₹4,410 crore). Life Sciences and Healthcare delivered the fastest growth at "
                "14.8% YoY, contributing ₹3,185 crore.\n\n"
                "Geographically, North America represented 52% of revenue, Continental Europe 19%, "
                "the United Kingdom 15%, and India & Rest of World 14%. Total contract value (TCV) "
                "signed during FY2025 reached a record $3.8 billion."
            ),
            (
                "Balance Sheet, Cash Flow, and Capital Allocation — FY2025\n\n"
                "Free cash flow stood at ₹4,210 crore, representing 91.1% of net profit. Cash and cash "
                "equivalents plus marketable investments totaled ₹9,450 crore as of March 31, 2025. "
                "The company remained debt-free with zero long-term borrowings.\n\n"
                "The Board recommended a final dividend of ₹42 per equity share, bringing total "
                "FY2025 dividend payout to ₹78 per share. Employee headcount closed at 68,500 with "
                "voluntary attrition declining to 12.1% from 14.3% in FY2024."
            ),
        ],
    },
    {
        "filename": "acme_it_annual_report_fy2024.pdf",
        "title": "Acme IT Services Annual Report FY2024 (Synthetic Demo)",
        "company": "Acme IT Services",
        "ticker": "ACMEIT.NS",
        "financial_year": "FY2024",
        "doc_type": "annual_report",
        "pages": [
            (
                "Acme IT Services Limited — Annual Report FY2024 (SYNTHETIC SAMPLE DATA)\n\n"
                "Financial Performance Summary\n"
                "In FY2024, consolidated revenue was ₹22,400 crore, up 6.2% YoY. Operating profit "
                "reached ₹5,241 crore with an operating margin of 23.4%. Net profit was ₹4,180 crore "
                "and diluted EPS was ₹114.30.\n\n"
                "Total contract value (TCV) won during FY2024 was $3.2 billion. Attrition on a "
                "trailing twelve-month basis stood at 14.3% with closing headcount of 66,200."
            ),
        ],
    },
    {
        "filename": "zenith_tech_investor_pres_fy2025.pdf",
        "title": "Zenith Tech Investor Presentation FY2025 (Synthetic Demo)",
        "company": "Zenith Tech",
        "ticker": "ZENITH.NS",
        "financial_year": "FY2025",
        "doc_type": "investor_presentation",
        "pages": [
            (
                "Zenith Tech Limited — Investor Presentation FY2025 (SYNTHETIC SAMPLE DATA)\n\n"
                "Headline Financial Metrics\n"
                "Zenith Tech reported FY2025 consolidated revenue of ₹18,900 crore, up 11.2% YoY. "
                "Operating margin improved to 21.5% (EBIT of ₹4,063 crore), driven by cloud automation "
                "and AI delivery productivity. Net profit rose to ₹3,150 crore.\n\n"
                "Large deal pipeline totaled $2.9 billion in FY2025. Dividend payout for the year was "
                "₹55 per share. Cash reserves totaled ₹6,120 crore with long-term debt of ₹420 crore."
            ),
            (
                "Strategic Priorities and AI Investments — FY2025\n\n"
                "Zenith Tech invested ₹680 crore in generative AI platforms and upskilled 42,000 "
                "engineers on cloud-native architectures. Cloud and Data Analytics grew 19.6% YoY "
                "and accounted for 41% of consolidated revenue.\n\n"
                "Key risk factors disclosed include macroeconomic slowdown in North America, "
                "foreign currency volatility (INR/USD), and rising cybersecurity compliance costs."
            ),
        ],
    },
]


def create_pdf_bytes_from_pages(pages_text: List[str]) -> bytes:
    """Create a valid multi-page text PDF in memory using PyMuPDF."""
    doc = fitz.open()
    try:
        for text in pages_text:
            page = doc.new_page(width=612, height=792)
            rect = fitz.Rect(50, 50, 562, 742)
            page.insert_textbox(rect, text, fontsize=11, fontname="helv")
        return doc.tobytes()
    finally:
        doc.close()


def generate_sample_pdfs(output_dir: Path) -> List[Dict[str, Any]]:
    """Write synthetic sample financial PDFs into `output_dir` and return metadata list."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    written: List[Dict[str, Any]] = []
    for spec in SAMPLE_DOCUMENTS:
        pdf_path = output_dir / spec["filename"]
        pdf_path.write_bytes(create_pdf_bytes_from_pages(spec["pages"]))
        written.append({**spec, "path": str(pdf_path)})
    return written
