# python-for-android の start.c（Python を起動する C のコード）に、
#  1) 環境変数 PYTHONHOME / PYTHONPATH を無視する設定
#  2) 起動に失敗したときの診断ログ（stdlib.zip の有無、zlib が読めるか、検索パス）
# を入れる。CI（GitHub Actions）で使う。 使い方: python3 patch_p4a_start.py <p4aのフォルダ>
import sys, pathlib

root = pathlib.Path(sys.argv[1])
p = root / 'pythonforandroid/bootstraps/common/build/jni/application/src/start.c'
s = p.read_text(encoding='utf-8')
if 'DIAG' in s:
    print('already patched'); sys.exit(0)

def rep(old, new):
    global s
    if s.count(old) != 1:
        sys.exit('anchor not found exactly once: %r (count=%d)' % (old, s.count(old)))
    s = s.replace(old, new)

rep('#include <stdlib.h>\n', '#include <stdlib.h>\n#include <dlfcn.h>\n#include <sys/stat.h>\n')

rep('      config.program_name = L"android_python";\n',
    '      config.program_name = L"android_python";\n'
    '      config.use_environment = 0;        /* PYTHONHOME/PYTHONPATH を読まない */\n'
    '      config.user_site_directory = 0;\n')

rep('    PyStatus status = Py_InitializeFromConfig(&config);\n',
'''    {
      char diag_zip[512], diag_zlib[512];
      struct stat diag_st;
      snprintf(diag_zip, sizeof(diag_zip), "%s/stdlib.zip", python_bundle_dir);
      snprintf(diag_zlib, sizeof(diag_zlib), "%s/modules/zlib.cpython-%d%d.so",
               python_bundle_dir, PY_MAJOR_VERSION, PY_MINOR_VERSION);
      if (stat(diag_zip, &diag_st) == 0) {
        LOGP("DIAG stdlib.zip size=%ld", (long)diag_st.st_size);
      } else {
        LOGP("DIAG stdlib.zip MISSING: %s", diag_zip);
      }
      void *diag_h = dlopen(diag_zlib, RTLD_NOW);
      if (diag_h) {
        LOGP("DIAG zlib dlopen OK");
      } else {
        LOGP("DIAG zlib dlopen FAILED: %s", dlerror());
      }
      for (int diag_i = 0; diag_i < (int)config.module_search_paths.length; diag_i++) {
        LOGP("DIAG search path[%d]=%ls", diag_i, config.module_search_paths.items[diag_i]);
      }
    }
    PyStatus status = Py_InitializeFromConfig(&config);
''')
p.write_text(s, encoding='utf-8')
print('patched', p)
