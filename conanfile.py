import os
from conan import ConanFile
from conan.errors import ConanException
from conan.tools.files import copy
import yaml
import shutil


class Pdfl18installerConan(ConanFile):
    name = "pdfl18_installer"
    version = "1.0.0"
    license = "Proprietary"
    url = "https://github.com/datalogics/pdfl18_installer"
    description = "Consumes adobe_pdf_library and makes installers"
    settings = "os", "compiler", "build_type", "arch"
    options = {
        'license_managed': [True, False]
    }
    default_options = {
        'license_managed': False
    }

    def _webtopdf_supported(self):
        # WebToPDF is published for Windows (x86_64 + ARM64), Linux
        # (x86_64 + ARM), and macOS ARM.  Gating the dependency (and
        # the sample that uses it) keeps bootstrap from failing with
        # "no compatible configuration" on platforms where no binary
        # exists.
        os_ = str(self.settings.os)
        arch = str(self.settings.arch)
        return (os_ == "Windows" and arch in ("x86_64", "armv8")) or \
               (os_ == "Linux"   and arch in ("x86_64", "armv8")) or \
               (os_ == "Macos"   and arch == "armv8")

    def _office_to_pdf_supported(self):
        # The OfficeToPDF plugin is published for Windows x86_64, Linux
        # (x86_64 + ARM), and macOS ARM.  Gated like WebToPDF, so bootstrap
        # does not fail where no binary exists.
        os_ = str(self.settings.os)
        arch = str(self.settings.arch)
        return (os_ == "Windows" and arch == "x86_64") or \
               (os_ == "Linux"   and arch in ("x86_64", "armv8")) or \
               (os_ == "Macos"   and arch == "armv8")

    def _pdf_to_office_supported(self):
        # The PDF-to-Office runtime, which APDFL loads by name for
        # ConvertToOffice, is published for Windows (x86_64 + x86) and Linux
        # (x86_64 + ARM).  It matches the platforms where APDFL enables
        # PDF-to-Office conversion.
        os_ = str(self.settings.os)
        arch = str(self.settings.arch)
        return (os_ == "Windows" and arch in ("x86_64", "x86")) or \
               (os_ == "Linux"   and arch in ("x86_64", "armv8"))

    def _ocr_supported(self):
        # Mirrors ocr_unsupported_platforms in the APDFL tree: the
        # apdfl-ocrengine package is published for every platform except
        # these, and the OCR samples only appear in the solutions/makefile
        # targets that build on the supported ones.
        unsupported = ('AIX/ppc64', 'SunOS/sparcv9', 'Linux/x86',
                       'Windows/x86', 'Android/*', 'iOS/*')
        os_ = str(self.settings.os)
        arch = str(self.settings.arch)
        return not any(candidate in unsupported
                       for candidate in (f'{os_}/{arch}', f'{os_}/*'))

    @property
    def _requirements(self):
        return self.conan_data['requirements']

    def requirements(self):
        self.requires(self._requirements['adobe_pdf_library'])
        if self.options.license_managed:
            # adobe_pdf_library holds only the standard binaries. apdfl-lm
            # holds the License Managed ones, and it rejects a platform
            # without them.
            self.requires(self._requirements['apdfl-lm'])
        if self._ocr_supported():
            self.requires(self._requirements['apdfl-ocrengine'])
        self.requires(self._requirements['apdfl-resources'])
        self.requires(self._requirements['apdfl-sample-input'])
        if self._webtopdf_supported():
            self.requires(self._requirements['webtopdf'])
        if self._office_to_pdf_supported():
            self.requires(self._requirements['office-to-pdf-sdk'])
        if self._pdf_to_office_supported():
            self.requires(self._requirements['pdf-to-office-support'])
        self.requires(self._requirements['installer-resources'])
        self.requires(self._requirements['tessdata'])

    def layout(self):
        self.folders.build = "build"
        self.folders.generators = self.folders.build

    def copy_apdfl(self, destination):

        apdfl_pkg = self.dependencies["adobe_pdf_library"]

        copy(self, "*.dll", src=apdfl_pkg.cpp_info.bindir, dst=destination, excludes="*DLI_PDFL*")
        if self.settings.os == "Windows":
            copy(self, "DL210PDFL.lib", src=apdfl_pkg.cpp_info.libdirs[0], dst=destination)
        copy(self, "*.ppi", src=apdfl_pkg.cpp_info.bindir, dst=destination)
        copy(self, "*", src=apdfl_pkg.cpp_info.frameworkdirs[0], dst=destination, excludes="*DLI_PDFL*")
        copy(self, "*.dylib*", src=apdfl_pkg.cpp_info.libdirs[0], dst=destination, keep_path=False)
        copy(self, "*.so*", src=apdfl_pkg.cpp_info.libdirs[0], dst=destination, keep_path=False)
        copy(self, "*.ppi*", src=apdfl_pkg.cpp_info.libdirs[0], dst=destination, keep_path=False)

        forms_ext_bin = os.path.join(apdfl_pkg.package_folder, 'formsextbin')
        forms_ext_lib = os.path.join(apdfl_pkg.package_folder, 'formsextlib')

        javascripts = os.path.join(forms_ext_bin, 'JavaScripts')
        pdfplug_ins = os.path.join(forms_ext_bin, 'pdfplug_ins')

        copy(self, '*', src=javascripts, dst=os.path.join(destination, 'JavaScripts'))
        copy(self, '*', src=pdfplug_ins, dst=os.path.join(destination, 'pdfplug_ins'))

        copy(self, "*.dll", src=forms_ext_bin, dst=destination)
        copy(self, "*.ppi", src=forms_ext_bin, dst=destination)
        if self.settings.os != "Windows":
            copy(self, "*", src=forms_ext_lib, dst=destination)

        tessdata_path = os.path.join(apdfl_pkg.cpp_info.bindir, "tessdata4")
        if os.path.isdir(tessdata_path):
            copy(self, "*", src=tessdata_path, dst=os.path.join(destination, "tessdata4"), keep_path=True)

    def copy_license_managed(self, destination):
        # apdfl-lm holds only the License Managed binaries, in folders with
        # the names of the adobe_pdf_library folders. Call this after
        # copy_apdfl, so that they replace the standard ones.
        # overwrite_equal: replace a standard file even when its size and time
        # are the same.
        lm_folder = self.dependencies['apdfl-lm'].package_folder
        copied = []
        for folder in ('bin', 'lib', 'Frameworks', 'formsextbin', 'formsextlib'):
            copied += copy(self, "*", src=os.path.join(lm_folder, folder), dst=destination,
                           excludes="*.pdb", overwrite_equal=True)
        if not copied:
            raise ConanException(f'apdfl-lm package at {lm_folder} has no License Managed binaries')

    def copy_ocrengine(self, destination):
        # APDFL 21.0.0+p1d moved the OCREngine plug-in, the dltesseract5
        # runtime, and the OCR public headers out of adobe_pdf_library into
        # the companion apdfl-ocrengine package. Windows keeps the plug-in
        # and runtime in bin/, other platforms in lib/, and on macOS the
        # plug-in is a framework bundle under Frameworks/.
        ocr_pkg = self.dependencies['apdfl-ocrengine']

        copy(self, "*.h", src=os.path.join(ocr_pkg.package_folder, 'include'),
             dst='CPlusPlus/Include/Headers', keep_path=False)

        copy(self, "*", src=ocr_pkg.cpp_info.bindir, dst=destination,
             keep_path=False)
        copy(self, "*", src=ocr_pkg.cpp_info.libdirs[0], dst=destination,
             keep_path=False)
        copy(self, "*", src=ocr_pkg.cpp_info.frameworkdirs[0], dst=destination)

    def copy_ocr(self, destination):
        tessdata_pkg = self.dependencies['tessdata']
        copy(self, "*", src=os.path.join(tessdata_pkg.package_folder, 'share', 'tessdata'),
             dst=os.path.join(destination, "tessdata4"),
             keep_path=True)

    def copy_webtopdf(self, destination):
        # The webtopdf conan package installs its public headers under
        # include/WebToPDF/ (namespaced by plugin name). The ConvertWebToPDF
        # sample includes them flat (e.g. "WebToPDFCalls.h") to match the
        # XPS2PDFCalls.h convention, so strip the WebToPDF/ subdir when
        # copying into the samples' include tree.
        webtopdf_pkg = self.dependencies["webtopdf"]
        webtopdf_inc = os.path.join(webtopdf_pkg.package_folder, "include", "WebToPDF")
        copy(self, "*.h", src=webtopdf_inc,
             dst="CPlusPlus/Include/Headers", keep_path=False)

        # WebToPDF's CMake target sets PREFIX "" / SUFFIX ".ppi", so the
        # plugin is named WebToPDF.ppi on every platform.  CMake routes
        # the file via RUNTIME on Windows (lands in bin/) and LIBRARY on
        # Unix (lands in lib/), so copy from both candidate directories
        # to cover the platform layout difference.
        copy(self, "WebToPDF.ppi", src=webtopdf_pkg.cpp_info.bindir,
             dst=destination, keep_path=False)
        copy(self, "WebToPDF.ppi", src=webtopdf_pkg.cpp_info.libdirs[0],
             dst=destination, keep_path=False)

    def copy_office_to_pdf(self, destination):
        # The office-to-pdf-sdk package installs the plugin's public headers
        # under include/OfficeToPDF/.  ConvertWordToPDF includes them flat
        # (e.g. "OfficeToPDFCalls.h"), as ConvertWebToPDF does its own.
        office_pkg = self.dependencies["office-to-pdf-sdk"]
        office_inc = os.path.join(office_pkg.package_folder, "include", "OfficeToPDF")
        copy(self, "*.h", src=office_inc,
             dst="CPlusPlus/Include/Headers", keep_path=False)

        # The plugin, DL<major><minor>OfficeToPDF.ppi, is a file in bin/ on
        # Windows, a symlink chain in lib/ on Linux (.ppi -> .ppi.<version>
        # -> .ppi.<version>.<rel>), and a bundle directory in lib/ on macOS.
        # copy() recreates a symlink without following it, so the Linux chain
        # is copied whole.  copy() matches files, not directories, so the
        # bundle is copied by the files under it, keeping its layout and its
        # symlinks.
        copy(self, "*OfficeToPDF.ppi", src=office_pkg.cpp_info.bindir,
             dst=destination, keep_path=False)
        if self.settings.os == "Linux":
            copy(self, "*OfficeToPDF.ppi*", src=office_pkg.cpp_info.libdirs[0],
                 dst=destination, keep_path=False)
        copy(self, "*OfficeToPDF.ppi/*", src=office_pkg.cpp_info.libdirs[0],
             dst=destination)

    def copy_pdf_to_office(self, destination):
        # APDFL loads the PDF-to-Office library by file name at run time, so
        # it must sit next to the APDFL binaries: on Windows beside the
        # executable's DLLs, on Linux in the first plug-in directory.  The
        # package keeps the .dll (with its import .lib) and the .so in lib/.
        pdf2office_pkg = self.dependencies["pdf-to-office-support"]
        pattern = "*.dll" if self.settings.os == "Windows" else "*.so"
        copy(self, pattern, src=pdf2office_pkg.cpp_info.libdirs[0],
             dst=destination, keep_path=False)

    def _imports(self):
        pdfl_pkg_inc = os.path.join(self.dependencies["adobe_pdf_library"].package_folder, 'include')
        pdfl_pkg_src = os.path.join(self.dependencies["adobe_pdf_library"].package_folder, 'src')
        copy(self, '*', src=pdfl_pkg_inc, dst='CPlusPlus/Include/Headers',
             excludes=['CAXE*.h', 'axe*.h', 'OBIB.h'])
        copy(self, 'PDFLInit*', src=pdfl_pkg_src, dst='CPlusPlus/Include/Source')

        # APDFL 21+ ships the runtime Resources directory as a separate
        # apdfl-resources package; content lives under Resources/ inside
        # the package folder.
        apdfl_rsc = os.path.join(
            self.dependencies['apdfl-resources'].package_folder, 'Resources')
        if not os.path.isdir(apdfl_rsc):
            raise ConanException(
                f'apdfl-resources package does not contain a Resources/ '
                f'directory at {apdfl_rsc}'
            )
        copy(self, '*', src=apdfl_rsc, dst='Resources')

        # APDFL 21+ also ships the sample-input data as its own
        # apdfl-sample-input package; content lives under Sample_Input/.
        sample_input_src = os.path.join(
            self.dependencies['apdfl-sample-input'].package_folder, 'Sample_Input')
        if not os.path.isdir(sample_input_src):
            raise ConanException(
                f'apdfl-sample-input package does not contain a Sample_Input/ '
                f'directory at {sample_input_src}'
            )
        copy(self, '*', src=sample_input_src, dst='Resources/Sample_Input')

        self.copy_apdfl(destination='CPlusPlus/Binaries')
        if self.options.license_managed:
            self.copy_license_managed(destination='CPlusPlus/Binaries')
        self.copy_ocr(destination='CPlusPlus/Binaries')
        if self._ocr_supported():
            self.copy_ocrengine(destination='CPlusPlus/Binaries')
        if self._webtopdf_supported():
            self.copy_webtopdf(destination='CPlusPlus/Binaries')
        if self._office_to_pdf_supported():
            self.copy_office_to_pdf(destination='CPlusPlus/Binaries')
        if self._pdf_to_office_supported():
            self.copy_pdf_to_office(destination='CPlusPlus/Binaries')


    def generate(self):
        self._imports()

    def source(self):
        pass

    def build(self):
        pass

    def package(self):
        pass

    def package_info(self):
        pass