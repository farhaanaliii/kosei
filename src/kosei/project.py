import os
import shutil
import json
import hashlib
import getpass
import configparser
from xml.etree import ElementTree
from pathlib import Path

from kosei.constants import BUFFER_SIZE


class Project:
	def __init__(self, project_folder: Path, release: bool = False):
		self.path = project_folder
		self.release = release
		self.signing_env = {}
		self._init_paths()
		
		self._strings_root = ElementTree.parse(self.res / "values" / "strings.xml").getroot()
		self._manifest_root = ElementTree.parse(self.manifest).getroot()
		self._android_ns = "{http://schemas.android.com/apk/res/android}"
		
		self._cache = json.loads(self._cache_file.read_text()) if self._cache_file.exists() else {}
		
		self._init_app()
	
	def _init_app(self):
		self.app_name = self.get_string("app_name")
		self.package_name = self._manifest_root.get("package")
		
		uses_sdk = self._manifest_root.find("uses-sdk")
		self.min_api = uses_sdk.get(f"{self._android_ns}minSdkVersion")
		
		self.version_name = self._manifest_root.get(f"{self._android_ns}versionName")
		self.apk = self.build / f"{self.app_name}_unsigned.apk"
		self.aligned_apk = self.build / f"{self.app_name}_aligned.apk"

	def load_config(self) -> bool:
		def fail(message):
			print(message)
			return False

		allowed = {"build": {"java_version", "heap", "output_dir"}, "signing": {"keystore", "alias", "keystore_password_env", "key_password_env"}}
		parser = configparser.ConfigParser(interpolation=None)
		try:
			parser.read(self.path / "kosei.ini", encoding="utf-8")
		except (configparser.Error, UnicodeDecodeError) as e:
			return fail(f"[x] invalid kosei.ini: {str(e).splitlines()[0]}")

		values = {}
		for section in parser.sections():
			if section not in allowed:
				return fail(f"[x] invalid kosei.ini: unknown section '{section}'")
			unknown = set(parser[section]) - allowed[section]
			if unknown:
				return fail(f"[x] invalid kosei.ini: unknown key '{sorted(unknown)[0]}' in [{section}]")
			values.update(parser[section])

		self.java_version = values.get("java_version", "16")
		self.heap = values.get("heap", "256m")
		self.output_dir = self.path / Path(values.get("output_dir", ".")).expanduser()
		self.signed_apk = self.output_dir / f"{self.app_name}_v{self.version_name}{'_release' if self.release else ''}.apk"

		if self.release:
			application = self._manifest_root.find("application")
			if application is not None and application.get(f"{self._android_ns}debuggable") == "true":
				return fail('[x] release build refused: manifest sets android:debuggable="true"')

			for key in ("keystore", "alias", "keystore_password_env", "key_password_env"):
				if not values.get(key):
					return fail(f"[x] release build needs '{key}' in [signing] of kosei.ini")
				setattr(self, key, values[key])

			self.keystore = self.path / Path(self.keystore).expanduser()
			if not self.keystore.is_file():
				return fail(f"[x] keystore not found: {self.keystore}")
			if self.keystore.read_bytes()[:4] == b"\xfe\xed\xfe\xed":
				return fail("[x] JKS keystores are not supported on Android, convert to PKCS12: keytool -importkeystore -srckeystore <old> -destkeystore <new>.p12 -deststoretype PKCS12")

		self.output_dir.mkdir(parents=True, exist_ok=True)
		return True

	def load_signing_passwords(self) -> bool:
		passwords = [(self.keystore_password_env, "keystore password"), (self.key_password_env, "key password")]
		if self.keystore_password_env == self.key_password_env:
			passwords = [(self.keystore_password_env, "signing password")]

		for name, label in passwords:
			try:
				self.signing_env[name] = os.environ[name] if name in os.environ else getpass.getpass(f"[*] {label}: ")
			except (EOFError, KeyboardInterrupt):
				print("\n[x] no password given")
				return False

		return True
	
	def get_string(self, name: str) -> str:
		element = self._strings_root.find(f"./string[@name='{name}']")
		return element.text if element is not None else None

	def _init_paths(self):
		self.build = self.path / "build" / ("release" if self.release else "debug")
		self.temp = self.build / "temp"
		self.generated = self.build / "generated"
		self.bin = self.build / "bin"
		self.compiled = self.build / "compiled"
		
		self._cache_file = self.build / "cache.json"
		
		main_dir = self.path / "app" / "src" / "main"
		self.manifest = main_dir / "AndroidManifest.xml"
		self.res = main_dir / "res"
		self.src = main_dir / "java"
		self.assets = main_dir / "assets"
		self.native_libs = main_dir / "jniLibs"
		
		for path in (self.build, self.temp, self.generated, self.bin, self.compiled):
			path.mkdir(parents=True, exist_ok=True)
	
	@property
	def libs(self) -> list:
		return list((self.path / "app" / "libs").glob("*.jar"))
	
	def check_deleted_files(self):
		# The cache only tracks files that exist, so a deleted or renamed
		# file would never count as modified and its stale output would
		# keep shipping in the APK. Wipe the outputs and rebuild fully.
		# Build only, creating a Project or cleaning must not wipe anything.
		if any(not Path(cached).exists() for cached in self._cache):
			print("[*] deleted files detected, rebuilding")
			for path in (self.compiled, self.bin, self.generated):
				shutil.rmtree(path, ignore_errors=True)
				path.mkdir(exist_ok=True)
			self._cache = {}
			self._cache_file.unlink()
	
	def clean(self) -> bool:
		build = self.path / "build"
		shutil.rmtree(build)
		print(f"[*] Cleaned build directory '{build}'")
		return True
		
	def _get_hash(self, path: Path) -> str:
		digest = hashlib.sha256()
		with path.open("rb") as f:
			while True:
				chunk = f.read(BUFFER_SIZE)
				if not chunk:
					break
				digest.update(chunk)
		return digest.hexdigest()
	
	def filter_modified(self, paths: list) -> list:
		return [p for p in paths if p.is_file() and self._cache.get(str(p)) != self._get_hash(p)]

	def update_cache(self, paths: list) -> None:
		for p in paths:
			if p.is_file():
				self._cache[str(p)] = self._get_hash(p)
		self._cache_file.write_text(json.dumps(self._cache))

