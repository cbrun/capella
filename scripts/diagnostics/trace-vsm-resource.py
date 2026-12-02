"""Log VSM resource ownership in the disposable migration test runtime."""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

home = Path(sys.argv[1]).resolve()
plugins = home / "plugins"
(ecj,) = plugins.glob("org.eclipse.jdt.core.compiler.batch_*.jar")
java = home / "jre/bin/java"


def patch_bundle(bundle, version, resource_path, before, trace):
    runtime = plugins / f"{bundle}_{version}.jar"
    sources = plugins / f"{bundle}.source_{version}.jar"
    with zipfile.ZipFile(sources) as archive:
        text = archive.read(resource_path).decode()
    if text.count(before) != 1:
        raise SystemExit(f"Cannot locate the VSM probe hook in {resource_path}")

    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        code = work / Path(resource_path).name
        code.write_text(text.replace(before, trace + before))
        compiled = work / "classes"
        args = work / "ecj.args"
        classpath = ":".join(str(p) for p in sorted(plugins.glob("*.jar")))
        args.write_text(f'-nowarn -21 -proc:none\n-cp "{classpath}"\n-d "{compiled}"\n"{code}"\n')
        subprocess.run([java, "-jar", ecj, f"@{args}"], check=True)
        classes = {p.relative_to(compiled).as_posix(): p for p in compiled.rglob("*.class")}
        if resource_path.replace(".java", ".class") not in classes:
            raise SystemExit(f"VSM probe did not compile: {resource_path}")
        tmp = runtime.with_suffix(".probe.jar")
        with zipfile.ZipFile(runtime) as original, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as patched:
            for entry in original.infolist():
                if entry.filename not in classes:
                    patched.writestr(entry, original.read(entry))
            for name, file in classes.items():
                patched.write(file, name)
        tmp.replace(runtime)
    print(f"VSM diagnostic probe installed in {runtime.name}")


patch_bundle(
    "org.eclipse.emf.ecore", "2.40.0.v20250803-1633",
    "org/eclipse/emf/ecore/resource/impl/ResourceImpl.java",
    "    this.resourceSet = resourceSet;\n",
    """    if (Boolean.getBoolean("capella.workspace.diagnostics") && oldResourceSet != null && resourceSet != oldResourceSet && getURI() != null
        && "odesign".equals(getURI().fileExtension())) {
      new Throwable("VSM_TRACE " + System.nanoTime() + " RESOURCE_MOVED resource="
          + System.identityHashCode(this) + " uri=" + getURI() + " oldSet="
          + System.identityHashCode(oldResourceSet) + " newSet=" + System.identityHashCode(resourceSet)
          + " thread=" + Thread.currentThread().getName()).printStackTrace(System.err);
    }
""",
)

patch_bundle(
    "org.eclipse.sirius", "7.5.1.202610291511",
    "org/eclipse/sirius/business/internal/session/danalysis/SessionResourcesTracker.java",
    "                        ModelUtils.resolveAll(vsmResource, true);\n",
    """                        if (Boolean.getBoolean("capella.workspace.diagnostics") && (session.getID().contains("representationDescription") || vsmResource.getResourceSet() == null)) {
                            System.err.println("VSM_TRACE " + System.nanoTime() + " RESOLVE resource="
                                    + System.identityHashCode(vsmResource) + " uri=" + vsmResource.getURI()
                                    + " set=" + System.identityHashCode(vsmResource.getResourceSet())
                                    + " session=" + session.getID() + " instance=" + System.identityHashCode(session)
                                    + " thread=" + Thread.currentThread().getName());
                        }
""",
)
