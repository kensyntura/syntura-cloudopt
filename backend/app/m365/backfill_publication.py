from __future__ import annotations
import argparse
from pathlib import Path
from app.m365.detailed_publication import publish_detailed_snapshot


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--assessment-id", required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--backend", required=True)
    a=p.parse_args()
    result=publish_detailed_snapshot(a.assessment_id, Path(a.source), Path(a.backend))
    print(result)

if __name__=="__main__": main()
