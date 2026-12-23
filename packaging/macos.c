// macOS application entry point. Resolve paths from the bundle, never the current directory.
#include <CoreFoundation/CoreFoundation.h>
#include <mach-o/dyld.h>
#include <limits.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <libgen.h>
int main(int argc, char **argv) {
    char raw[PATH_MAX], path[PATH_MAX], python[PATH_MAX], desktop[PATH_MAX];
    uint32_t size = sizeof raw;
    if (_NSGetExecutablePath(raw, &size) || !realpath(raw, path)) return 1;
    char *dir = dirname(path);
    if (snprintf(python, sizeof python, "%s/../Resources/python/bin/python3.12", dir) >= (int)sizeof python ||
        snprintf(desktop, sizeof desktop, "%s/../Resources/app/desktop.py", dir) >= (int)sizeof desktop) return 1;
    char **args = calloc((size_t)argc+7, sizeof(char *));
    if (!args) return 1;
    int i = 0;
    args[i++] = python;
    args[i++] = "-I";
    args[i++] = "-B";
    args[i++] = "-X";
    args[i++] = "utf8";
    args[i++] = desktop;
    for (int j = 1; j < argc; j++)
        if (strncmp(argv[j], "-psn_", 5)) args[i++] = argv[j];
    // Finder launches do not inherit a shell profile. Include the platform utilities used for system info.
    char *search = NULL;
    if (asprintf(&search, "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin:%s", getenv("PATH") ? getenv("PATH") : "/usr/bin") > 0) {
        setenv("PATH", search, 1);
        free(search);
    }
    setenv("LEBOTBENCH_DESKTOP_MODE", "1", 1);
    execv(python, args);
    perror("Cannot start bundled runtime");
    return 1;
}
