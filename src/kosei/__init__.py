import argparse
from pathlib import Path

from .project import Project
from .generator import create_project
from . import aapt
from . import dalvikvm
from . import setup
from .constants import __version__


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="kosei",
        description="Compiles, packages, and signs Android APKs directly on Android via Termux."
    )
    parser.add_argument("--version", action="version", version=f"kosei {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)
    
    new = subparsers.add_parser("new", help="Create a new Android app project")
    new.add_argument("name", help="App name (e.g. 'Hello')")
    new.add_argument("package", nargs="?", default=None, help="Package name (default: com.example.<name>)")
    new.add_argument("directory", nargs="?", type=Path, default=None, help="Target directory (default: current directory)")
    new.add_argument("-p", "--package-name", dest="flag_package", help="Override package name")
    new.add_argument("-d", "--dir", dest="flag_dir", type=Path, help="Override target directory")
    
    build = subparsers.add_parser("build", help="Build an Android project into a signed APK")
    build.add_argument("project", nargs="?", type=Path, default=Path("."), help="Project directory (default: current directory)")
    build.add_argument("--release", action="store_true", help="Release build signed with the keystore from kosei.ini")
    
    clean = subparsers.add_parser("clean", help="Clean build artifacts for a project")
    clean.add_argument("project", nargs="?", type=Path, default=Path("."), help="Project directory (default: current directory)")

    setup_parser = subparsers.add_parser("setup", help="Download and set up toolchain dependencies")
    setup_parser.add_argument("-f", "--force", action="store_true", help="Force redownload all dependencies")

    original_format_help = parser.format_help

    def format_all_help() -> str:
        parts = [original_format_help()]
        for sub in dict.fromkeys(subparsers.choices.values()):
            parts.append(sub.format_help())
        return "\n".join(parts)

    parser.format_help = format_all_help

    args = parser.parse_args()
    
    if args.command == "new":
        package = args.flag_package or args.package
        directory = args.flag_dir or args.directory or Path(".")
        return 0 if create_project(app_name=args.name, package_name=package, path=directory.resolve()) else 1
    elif args.command == "clean":
        project_path = args.project.resolve()
        project = Project(project_path)
        return 0 if project.clean() else 1
    elif args.command == "setup":
        return 0 if setup.setup_toolchain(force=args.force) else 1
    elif args.command == "build":
        project_path = args.project.resolve()
        project = Project(project_path, args.release)
        if not project.load_config():
            return 1
        if not setup.ensure_dependencies():
            return 1

        project.check_deleted_files()
        print(f"[*] building '{project.app_name}'", flush=True)
        if args.release and not project.load_signing_passwords():
            return 1

        steps = [aapt.compile_resources, aapt.link_resources, dalvikvm.compile_java, dalvikvm.compile_classes, aapt.append_classes_and_libs, aapt.align_apk, dalvikvm.sign_apk]
        for step in steps:
            if not step(project):
                return 1
        print(f"[*] built '{project.app_name}' -> {project.signed_apk.name}")
        return 0


