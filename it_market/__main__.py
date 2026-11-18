import argparse
import sys
from pathlib import Path
from sqlite3 import Error as SQLiteError

from .crawler import crawl
from .history import History
from .runs import CrawlRun
from .sources import CITY_TERMS, SOURCES, Options, now
from .storage import write_csv


def export_history(argv):
    parser = argparse.ArgumentParser(description="Xuất toàn bộ kho tin đã lưu trong SQLite.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--features", action="store_true",
                        help="Xuất các trường lương, kỹ năng, kinh nghiệm và vị trí đã trích xuất.")
    args = parser.parse_args(argv)
    output = args.output or Path("data/job-features.csv" if args.features else "data/jobs-current.csv")
    try:
        with History.open() as history:
            jobs = list(history.jobs())
        if args.features:
            from .features import FEATURE_COLUMNS, extract_features
            write_csv(output, extract_features(jobs), columns=FEATURE_COLUMNS)
        else:
            write_csv(output, jobs)
    except (OSError, ValueError, SQLiteError) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        return 1
    print(f"Đã xuất {len(jobs)} tin từ SQLite vào {output}.")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "dashboard":
        from .dashboard import main as dashboard_main
        return dashboard_main(argv[1:])
    if argv and argv[0] == "export":
        return export_history(argv[1:])

    parser = argparse.ArgumentParser(description="Thu thập tin tuyển dụng IT tại Việt Nam.",
                                     epilog="Dùng python3 -m it_market dashboard để mở giao diện, hoặc export để xuất kho.")
    parser.add_argument("--query", default="", help="Từ khóa vị trí, công ty hoặc kỹ năng.")
    parser.add_argument("--city", choices=CITY_TERMS, help="Lọc theo địa điểm.")
    parser.add_argument("--days", type=int, choices=range(1, 91), metavar="1–90", help="Lọc theo số ngày kể từ khi đăng.")
    parser.add_argument("--pages", type=int, default=3, help="Số trang tối đa (mặc định 3).")
    parser.add_argument("--target", type=int, help="Dừng khi đủ số tin duy nhất trong lượt.")
    parser.add_argument("--source", choices=[*SOURCES, "all"], action="append", help="Nguồn thu thập. Có thể lặp lại.")
    parser.add_argument("--output", type=Path, help="Đường dẫn CSV đầu ra.")
    args = parser.parse_args(argv)
    if args.pages < 1:
        parser.error("--pages phải lớn hơn hoặc bằng 1.")
    if len(args.query.strip()) > 200:
        parser.error("--query chỉ nhận tối đa 200 ký tự.")
    if args.target is not None and args.target < 1:
        parser.error("--target phải lớn hơn hoặc bằng 1.")

    if args.source or args.target is not None:
        options = Options(args.pages, args.query.strip(), args.city, args.days, args.target)
        sources = args.source or ["techjobs"]
        if "all" in sources:
            live = [key for key, source in SOURCES.items() if source.available and not source.historical]
            sources = live + [key for key in sources if key != "all" and key not in live]
        output = args.output or Path("data/jobs.csv")
        run = CrawlRun(sources, options, output, on_log=lambda key, message: print(
            f"[{SOURCES[key].label if key else 'CSV'}] {message}", flush=True))
        run.execute()
        state = run.snapshot()
        if state["download_ready"]:
            print(f"Đã lưu {state['jobs']} tin IT vào {output}.")
        if args.target is not None and not state["target_reached"]:
            print(f"Chưa đủ mục tiêu {args.target} tin.", file=sys.stderr)
            return 1
        return 0 if state["status"] == "done" else 1

    args.output = args.output or Path("data/techjobs.csv")
    try:
        with History.open() as history:
            def log_job(row):
                history.record("techjobs", row, now().isoformat())

            jobs, retrieved, total = crawl(pages=args.pages, query=args.query.strip(), city=args.city,
                                            days=args.days, on_job=log_job)
        write_csv(args.output, jobs)
    except (OSError, ValueError, SQLiteError) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        return 1

    experience_count = sum(row["experience_raw"] is not None for row in jobs)
    salary_count = sum(row["salary_min"] is not None or row["salary_max"] is not None for row in jobs)
    print(f"TechJobs.vn trả {retrieved}/{total} tin khớp truy vấn. Đã lưu {len(jobs)} tin IT vào {args.output}.")
    print(f"Có thông tin kinh nghiệm: {experience_count}. Có lương công bố: {salary_count}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
