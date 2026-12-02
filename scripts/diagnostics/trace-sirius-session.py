"""Instrument only the unpacked Sirius test runtime; never package this JAR."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

home = Path(sys.argv[1]).resolve()
source = Path(sys.argv[2]).read_bytes()
expected = "87c6114cc271c5d9c0befd8c7e4eb8b32c523a79a63337fb2ba8754c155f1747"
if hashlib.sha256(source).hexdigest() != expected:
    raise SystemExit("Unexpected Sirius 7.5.1 source")
plugins = home / "plugins"
(sirius,) = plugins.glob("org.eclipse.sirius_7.5.1.202610291511.jar")
(ecj,) = plugins.glob("org.eclipse.jdt.core.compiler.batch_*.jar")
java = home / "jre/bin/java"

text = source.decode()
def replace_once(before, after):
    global text
    if text.count(before) != 1:
        raise SystemExit("Cannot locate Sirius trace hook")
    text = text.replace(before, after)

open_entry = "    @Override\n    public void open(final IProgressMonitor monitor) {"
replace_once(open_entry, """    private void traceRelation(String phase, boolean withStack) {
        if ((id.contains("-NAV") && id.contains("-ABS")) || id.contains("representationDescription")) {
            String message = "RELATION_TRACE " + System.nanoTime() + " " + phase + " "
                    + id + " instance=" + System.identityHashCode(this)
                    + " thread=" + Thread.currentThread().getName() + " open=" + isOpen()
                    + " interpreter=" + (interpreter != null);
            if (withStack) {
                new Throwable(message).printStackTrace(System.err);
            } else {
                System.err.println(message);
            }
        }
    }

""" + open_entry + '\n        traceRelation("OPEN.enter", true);')
replace_once("    public void close(IProgressMonitor monitor) {",
             '    public void close(IProgressMonitor monitor) {\n        traceRelation("CLOSE.enter", true);')
replace_once("        this.interpreter.setProperty(IInterpreter.FILES, null);",
             '        traceRelation("OPEN.configure", false);\n        this.interpreter.setProperty(IInterpreter.FILES, null);')
replace_once("        interpreter = null;", '        interpreter = null;\n        traceRelation("CLOSE.interpreterCleared", false);')
replace_once("            SessionManager.INSTANCE.remove(this);",
             '            SessionManager.INSTANCE.remove(this);\n            traceRelation("CLOSE.unregistered", false);')
replace_once("            super.setOpen(true);\n            close(new SubProgressMonitor(monitor, 10));",
             '            traceRelation("OPEN.originalException", false);\n'
             '            e.printStackTrace(System.err);\n'
             '            super.setOpen(true);\n            close(new SubProgressMonitor(monitor, 10));')

with tempfile.TemporaryDirectory() as work:
    work = Path(work)
    code = work / "DAnalysisSessionImpl.java"
    code.write_text(text)
    compiled = work / "classes"
    args = work / "ecj.args"
    classpath = ":".join(str(p) for p in sorted(plugins.glob("*.jar")))
    args.write_text(f'-nowarn -21 -proc:none\n-cp "{classpath}"\n-d "{compiled}"\n"{code}"\n')
    subprocess.run([java, "-jar", ecj, f"@{args}"], check=True)
    classes = {p.relative_to(compiled).as_posix(): p for p in compiled.rglob("*.class")}
    if not any(n.endswith("/DAnalysisSessionImpl.class") for n in classes):
        raise SystemExit("Sirius probe did not compile")
    tmp = sirius.with_suffix(".probe.jar")
    with zipfile.ZipFile(sirius) as original, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as patched:
        for entry in original.infolist():
            if entry.filename not in classes:
                patched.writestr(entry, original.read(entry))
        for name, file in classes.items():
            patched.write(file, name)
    tmp.replace(sirius)
print("Temporary Sirius session trace installed on " + sirius.name)
