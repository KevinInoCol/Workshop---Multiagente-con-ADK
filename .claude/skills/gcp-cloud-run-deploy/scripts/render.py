#!/usr/bin/env python3
"""Lee deploy.yaml (manifiesto unico) y genera los archivos que consume gcloud.

Sin dependencias: parser reducido de YAML (escalares + un nivel de anidamiento),
suficiente para el esquema cerrado del manifiesto.

Uso:
  render.py --validate deploy.yaml          # valida y muestra el resumen
  render.py --export   deploy.yaml          # imprime asignaciones para `eval` en bash
  render.py --render   deploy.yaml [outdir] # escribe outdir/{service,cloudbuild,policy}.yaml
"""

import os
import shlex
import sys

REQUIRED = ("project", "region", "repository", "image", "service")

DEFAULTS = {
    "tag": "latest",
    "port": 8080,
    "allow_unauthenticated": True,
    "build": "local",          # local | cloudbuild
    "dockerfile": "Dockerfile",
    "context": ".",
    "cpu": "1",
    "memory": "512Mi",
    "min_instances": 0,
    "max_instances": 3,
    "concurrency": 80,
    "timeout": 300,
    "service_account": "",
    "session_affinity": False,     # util para Streamlit/websockets con >1 instancia
    "execution_environment": "",   # gen1 | gen2 | ""
    "cloudbuild_machine": "",      # p.ej. E2_HIGHCPU_8
}

NAME_KEYS = ("project", "region", "repository", "image", "service", "tag")


# --------------------------------------------------------------------------- parseo

def _coerce(raw):
    v = raw.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    low = v.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "none", "~", ""):
        return ""
    if v.lstrip("-").isdigit():
        return int(v)
    return v


def _strip_comment(line):
    out, quote = [], None
    for i, ch in enumerate(line):
        if quote:
            out.append(ch)
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            out.append(ch)
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        else:
            out.append(ch)
    return "".join(out).rstrip()


def parse(path):
    data, current = {}, None
    with open(path, encoding="utf-8") as fh:
        for n, raw in enumerate(fh, 1):
            line = _strip_comment(raw.rstrip("\n"))
            if not line.strip():
                continue
            if line.lstrip().startswith("- "):
                die(f"{path}:{n}: el manifiesto no admite listas; usa mapas `clave: valor`")
            indent = len(line) - len(line.lstrip())
            key, sep, val = line.strip().partition(":")
            if not sep:
                die(f"{path}:{n}: se esperaba `clave: valor` y llego: {line.strip()!r}")
            key = key.strip()
            if indent == 0:
                if val.strip() == "":
                    current = {}
                    data[key] = current
                else:
                    data[key] = _coerce(val)
                    current = None
            else:
                if current is None:
                    die(f"{path}:{n}: '{key}' esta indentado pero no cuelga de ningun bloque")
                current[key] = _coerce(val)
    return data


def die(msg):
    sys.stderr.write(f"ERROR: {msg}\n")
    sys.exit(1)


def load(path):
    if not os.path.exists(path):
        die(f"no existe el manifiesto {path}. Crealo a partir de templates/deploy.yaml")
    data = parse(path)

    faltan = [k for k in REQUIRED if not str(data.get(k, "")).strip()]
    if faltan:
        die(f"faltan claves obligatorias en {path}: {', '.join(faltan)}")

    cfg = dict(DEFAULTS)
    env = data.pop("env", {}) or {}
    secrets = data.pop("secrets", {}) or {}
    for k, v in data.items():
        if k not in DEFAULTS and k not in REQUIRED:
            die(f"clave desconocida en {path}: '{k}'")
        cfg[k] = v
    cfg["env"] = env
    cfg["secrets"] = secrets

    if cfg["build"] not in ("local", "cloudbuild"):
        die("build debe ser 'local' o 'cloudbuild'")
    for k in NAME_KEYS:
        s = str(cfg[k])
        if s != s.strip() or " " in s:
            die(f"'{k}' no puede llevar espacios: {s!r}")
    if not str(cfg["port"]).isdigit():
        die("port debe ser un numero")
    cfg["image_uri"] = "{region}-docker.pkg.dev/{project}/{repository}/{image}:{tag}".format(**cfg)
    # Cloud Run no crea revision nueva si el service.yaml no cambia. Con un tag
    # mutable como :latest eso significa seguir sirviendo la imagen anterior en
    # silencio, asi que el servicio se despliega SIEMPRE por digest inmutable.
    digest = os.getenv("GCR_DIGEST", "").strip()
    cfg["image_ref"] = (
        "{region}-docker.pkg.dev/{project}/{repository}/{image}@{digest}".format(digest=digest, **cfg)
        if digest else cfg["image_uri"]
    )
    cfg["registry_host"] = f"{cfg['region']}-docker.pkg.dev"
    return cfg


# --------------------------------------------------------------------------- salidas

def q(v):
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def service_yaml(c):
    L = [
        "# Generado por la skill gcp-cloud-run-deploy. No editar a mano: edita deploy.yaml.",
        "apiVersion: serving.knative.dev/v1",
        "kind: Service",
        "metadata:",
        f"  name: {c['service']}",
        "spec:",
        "  template:",
        "    metadata:",
        "      annotations:",
        f'        autoscaling.knative.dev/minScale: "{c["min_instances"]}"',
        f'        autoscaling.knative.dev/maxScale: "{c["max_instances"]}"',
    ]
    if c["session_affinity"]:
        L.append('        run.googleapis.com/sessionAffinity: "true"')
    if c["execution_environment"]:
        L.append(f'        run.googleapis.com/execution-environment: {c["execution_environment"]}')
    L += [
        "    spec:",
        f"      containerConcurrency: {c['concurrency']}",
        f"      timeoutSeconds: {c['timeout']}",
    ]
    if c["service_account"]:
        L.append(f"      serviceAccountName: {c['service_account']}")
    L += [
        "      containers:",
        f"        - image: {c['image_ref']}",
        "          ports:",
        f"            - containerPort: {c['port']}",
    ]
    if c["env"] or c["secrets"]:
        L.append("          env:")
        for k, v in c["env"].items():
            L += [f"            - name: {k}", f"              value: {q(v)}"]
        for k, ref in c["secrets"].items():
            name, _, key = str(ref).partition(":")
            L += [
                f"            - name: {k}",
                "              valueFrom:",
                "                secretKeyRef:",
                f"                  name: {name}",
                f"                  key: {key or 'latest'}",
            ]
    L += [
        "          resources:",
        "            limits:",
        f'              cpu: "{c["cpu"]}"',
        f"              memory: {c['memory']}",
        "",
    ]
    return "\n".join(L)


def cloudbuild_yaml(c):
    L = [
        "# Generado por la skill gcp-cloud-run-deploy. No editar a mano: edita deploy.yaml.",
        "steps:",
        "  - name: 'gcr.io/cloud-builders/docker'",
        f"    args: ['build', '-f', '{c['dockerfile']}', '-t', '{c['image_uri']}', '{c['context']}']",
        "  - name: 'gcr.io/cloud-builders/docker'",
        f"    args: ['push', '{c['image_uri']}']",
        "images:",
        f"  - '{c['image_uri']}'",
    ]
    if c["cloudbuild_machine"]:
        L += ["options:", f"  machineType: {c['cloudbuild_machine']}"]
    return "\n".join(L) + "\n"


def policy_yaml(_c):
    return (
        "# Generado por la skill gcp-cloud-run-deploy. Acceso publico al servicio.\n"
        "bindings:\n"
        "- members:\n"
        "  - allUsers\n"
        "  role: roles/run.invoker\n"
    )


def resumen(c):
    lineas = [
        f"  proyecto      : {c['project']}",
        f"  region        : {c['region']}",
        f"  servicio      : {c['service']}",
        f"  imagen        : {c['image_uri']}",
        f"  build         : {c['build']}  (dockerfile: {c['dockerfile']}, contexto: {c['context']})",
        f"  puerto        : {c['port']}",
        f"  acceso        : {'publico (allUsers)' if c['allow_unauthenticated'] else 'privado'}",
        f"  recursos      : cpu={c['cpu']} mem={c['memory']} min={c['min_instances']} max={c['max_instances']}",
        f"  afinidad      : {'si' if c['session_affinity'] else 'no'}",
    ]
    if c["env"]:
        lineas.append(f"  env           : {', '.join(c['env'])}")
    if c["secrets"]:
        lineas.append(f"  secrets       : {', '.join(c['secrets'])}")
    return "\n".join(lineas)


def main():
    args = sys.argv[1:]
    if not args:
        die("uso: render.py --validate|--export|--render <deploy.yaml> [outdir]")
    modo, path = args[0], (args[1] if len(args) > 1 else "deploy.yaml")
    c = load(path)

    if modo == "--validate":
        print(resumen(c))
        return

    if modo == "--export":
        for k in list(DEFAULTS) + list(REQUIRED) + ["image_uri", "image_ref", "registry_host"]:
            print(f"GCR_{k.upper()}={shlex.quote(str(c[k]))}")
        print(f"GCR_PUBLIC={shlex.quote('1' if c['allow_unauthenticated'] else '0')}")
        nombres = " ".join(str(ref).partition(":")[0] for ref in c["secrets"].values())
        print(f"GCR_SECRET_NAMES={shlex.quote(nombres)}")
        return

    if modo == "--render":
        outdir = args[2] if len(args) > 2 else ".gcr-build"
        os.makedirs(outdir, exist_ok=True)
        escritos = [("service.yaml", service_yaml(c))]
        if c["build"] == "cloudbuild":
            escritos.append(("cloudbuild.yaml", cloudbuild_yaml(c)))
        if c["allow_unauthenticated"]:
            escritos.append(("gcr-service-policy.yaml", policy_yaml(c)))
        for nombre, contenido in escritos:
            with open(os.path.join(outdir, nombre), "w", encoding="utf-8") as fh:
                fh.write(contenido)
            print(os.path.join(outdir, nombre))
        return

    die(f"modo desconocido: {modo}")


if __name__ == "__main__":
    main()
