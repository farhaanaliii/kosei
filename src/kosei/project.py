import shutil
import json
import hashlib
from xml.etree import ElementTree
from pathlib import Path

from kosei.constants import BUFFER_SIZE


class Project:
	def __init__(self, project_folder: Path):
		self.path = project_folder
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
		
		version_name = self._manifest_root.get(f"{self._android_ns}versionName")
		self.apk = self.build / f"{self.app_name}_unsigned.apk"
		self.aligned_apk = self.build / f"{self.app_name}_aligned.apk"
		self.signed_apk = self.path / f"{self.app_name}_v{version_name}.apk"
	
	def get_string(self, name: str) -> str:
		element = self._strings_root.find(f"./string[@name='{name}']")
		return element.text if element is not None else None

	def _init_paths(self):
		self.build = self.path / "build"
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
			path.mkdir(exist_ok=True)
	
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
		if not self.build.exists():
			print(f"[*] Nothing to clean in '{self.path}'")
			return True

		shutil.rmtree(self.build)
		print(f"[*] Cleaned build directory '{self.build}'")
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

