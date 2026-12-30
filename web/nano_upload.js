// ComfyUI supplies the server, base path and authentication. No Studio or external service is used.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const project = { field: "source", title: "上传工程", accept: [".nfilm", ".json"] };
const uploads = {
    T8NanoProject: [project],
    T8NanoImport: [project],
    T8NanoScene: [
        { field: "model", title: "上传 3D 模型", accept: [".glb"] },
        { field: "environment", title: "上传环境光", accept: [".hdr", ".exr"] },
    ],
};
const attached = new WeakSet();
const folder = "Nano-Code2video";
const dirty = node => node.graph?.setDirtyCanvas(true, true);
const field = (node, id) => node.widgets?.find(w => w.name === id);
const ext = name => name.slice(name.lastIndexOf(".")).toLowerCase();

function notice(detail, severity = "error") {
    const toast = app.extensionManager?.toast;
    if (toast?.add) toast.add({ severity, summary: "Nano-Code2video", detail, life: severity === "error" ? 9000 : 3700 });
    else if (severity === "error") window.alert(detail);
}

function button(node, name, callback) {
    const w = node.addWidget("button", name, "", callback, { serialize: false, socketless: true });
    w.serialize = false;
    return w;
}

function resize(node) {
    if (!attached.has(node) || node.flags?.collapsed) return;
    const [w, h] = node.computeSize();
    const next = [Math.max(node.size[0], Math.min(w, 440), 295), Math.max(h, node.size[1])];
    if (next[0] !== node.size[0] || next[1] !== node.size[1]) node.setSize(next);
}

function checkPath(value) {
    return typeof value === "string" && value.split("/").every(p =>
        p && p !== "." && p !== ".." && !/[:\\\x00-\x1f]/.test(p));
}

async function checkFile(file, spec) {
    const type = ext(file.name);
    if (!file.size || !spec.accept.includes(type)) throw Error("请选择非空的 " + spec.accept.join(" / ") + " 文件");
    if (type === ".json") {
        if (file.size > 8 * 1024 * 1024) throw Error("工程 JSON 超过 8 MB，请导出 .nfilm");
        let p;
        try { p = JSON.parse(await file.text()); } catch { throw Error("无法解析工程 JSON，请检查文件"); }
        if (!p?.schema || !Array.isArray(p.shots) || !p.shots.length || !p.scene) {
            throw Error("请选 Nano-Code2video 工程 JSON。ComfyUI 工作流 JSON 应直接拖到画布。");
        }
        return;
    }
    const header = new Uint8Array(await file.slice(0, 16).arrayBuffer());
    const magic = (...bytes) => bytes.every((v, i) => header[i] === v);
    if (type === ".nfilm" && !magic(80, 75, 3, 4)) throw Error("工程包文件头无效，请重新导出 .nfilm");
    if (type === ".glb" && (!magic(103, 108, 84, 70, 2, 0, 0, 0) || header.length < 12 ||
        new DataView(header.buffer).getUint32(8, true) !== file.size)) throw Error("请使用完整的 GLB 2.0 模型");
    if (type === ".hdr" && !magic(35, 63)) throw Error("请检查 HDR 环境光文件");
    if (type === ".exr" && !magic(118, 47, 49, 1)) throw Error("请检查 EXR 环境光文件");
}

async function upload(file, spec, signal) {
    await checkFile(file, spec);
    if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
    const body = new FormData();
    const name = file.name.normalize("NFC").replace(/[\\/:*?"<>|\x00-\x1f]/g, "_").replace(/^\.+(?=.+\.)/, "");
    body.append("image", file, name);
    body.append("type", "input");
    body.append("subfolder", folder);
    const response = await api.fetchApi("/upload/image", { method: "POST", body, signal, timeoutMs: 600000 });
    if (response.status === 413) throw Error("超过云端上传大小限制。可导出精简工程或联系平台调整限制。");
    if (response.status === 401 || response.status === 403) throw Error("当前云端不允许上传此文件，请检查登录状态和平台权限。");
    if (!response.ok) throw Error(`上传未成功（HTTP ${response.status}），请检查平台支持的格式和文件大小。`);
    const result = await response.json().catch(() => null);
    const sub = result?.subfolder || "";
    if ((result?.type && result.type !== "input") || !checkPath(result?.name) ||
        (sub && !checkPath(sub)) || ext(file.name) !== ext(result.name)) {
        throw Error("平台没有返回有效的文件名。原设置已保留。");
    }
    const path = sub ? sub + "/" + result.name : result.name;
    return path.startsWith(folder + "/") ? "上传/" + path.slice(folder.length + 1) : "input/" + path;
}

function select(node, widget, value) {
    const options = widget.options;
    if (Array.isArray(options?.values) && !options.values.includes(value)) {
        options.values = [...options.values, value];
    }
    node.graph?.beforeChange?.(node);
    try {
        widget.value = value;
        widget.callback?.(value, app.canvas, node, app.canvas?.graph_mouse, null);
    } finally {
        node.graph?.afterChange?.(node);
        dirty(node);
    }
}

function addUpload(node, spec) {
    const label = spec.title + "  ·  " + spec.accept.join(" / ");
    let pending = null;
    const widget = button(node, label, () => {
        if (pending) {
            pending.abort();
            return;
        }
        const target = field(node, spec.field);
        if (!target) return notice("节点版本与界面不一致，请升级节点并刷新页面。");
        if (node.inputs?.some(i => i.name === spec.field && i.link != null)) {
            return notice("此输入由连线控制，请先断开该输入的连线。");
        }
        const picker = document.createElement("input");
        picker.type = "file";
        picker.accept = spec.accept.join(",");
        picker.onchange = async () => {
            const file = picker.files?.[0];
            if (!file || pending) return;
            const controller = new AbortController();
            const previous = target.value;
            pending = controller;
            widget.label = "上传中  ·  点击取消";
            dirty(node);
            try {
                const value = await upload(file, spec, controller.signal);
                if (controller.signal.aborted || !node.graph) return;
                if (target.value !== previous || field(node, spec.field) !== target ||
                    node.inputs?.some(i => i.name === spec.field && i.link != null)) {
                    return notice("上传期间已切换选择，未覆盖当前选择。", "warn");
                }
                select(node, target, value);
                notice(spec.field === "source" ? "已选中 " + value + "，运行时使用文件中的工程。" : "已选中 " + value, "success");
            } catch (error) {
                if (controller.signal.aborted) notice("已取消，原设置已保留。", "info");
                else notice(error instanceof TypeError ? "上传连接失败，请检查云端连接和文件大小。原设置已保留。" : error.message);
            } finally {
                pending = null;
                widget.label = label;
                dirty(node);
            }
        };
        picker.click();
    });
    widget.label = label;
}

function describeProject(node) {
    const source = field(node, "source");
    const sheet = field(node, "sheet");
    if (!source || !sheet) return;
    function describe() {
        const selected = source.value && source.value !== "-";
        const hint = selected
            ? "当前使用下方选中的工程文件。切回「-」后，手填 JSON 或上方模板生效。"
            : "新建用上方模板。读取 .nfilm 请点下方「上传工程」。\n也可在这里粘贴完整工程 JSON。";
        if (sheet.element) sheet.element.placeholder = hint;
        source.label = selected ? "工程文件 · 优先" : "工程文件";
        dirty(node);
    }
    const onChange = source.callback;
    source.callback = function (...args) {
        const result = onChange?.apply(this, args);
        describe();
        return result;
    };
    queueMicrotask(describe);
}

function addExport(node) {
    let files = [];
    const label = "下载导出文件";
    const widget = button(node, label, async () => {
        if (!files.length) return notice("请先运行导出。下载仅适用于 ComfyUI 输出目录中的文件。", "info");
        try {
            for (const item of files) {
                const params = new URLSearchParams({ type: "output", filename: item.filename, subfolder: item.subfolder });
                const response = await api.fetchApi("/view?" + params);
                if (!response.ok) throw Error("云端文件不可用，请重新导出（HTTP " + response.status + "）");
                const url = URL.createObjectURL(await response.blob());
                const a = document.createElement("a");
                a.href = url;
                a.download = item.filename;
                a.click();
                setTimeout(() => URL.revokeObjectURL(url), 60000);
            }
        } catch (error) { notice(error.message); }
    });
    const onExecuted = node.onExecuted;
    node.onExecuted = function (message, ...args) {
        const result = onExecuted?.call(this, message, ...args);
        files = (Array.isArray(message?.nano_files) ? message.nano_files : []).filter(f =>
            checkPath(f?.filename) && !f.filename.includes("/") && (!f.subfolder || checkPath(f.subfolder)) &&
            [".nfilm", ".srt", ".json", ".blend", ".glb"].includes(ext(f.filename)));
        widget.label = files.length ? "下载上次导出  ·  " + ext(files[0].filename) +
            (files.length > 1 ? "  × " + files.length : "") : label;
        dirty(node);
        return result;
    };
}

function attach(node) {
    const kind = node.comfyClass || node.type;
    const specs = uploads[kind];
    if (attached.has(node) || (!Array.isArray(specs) && kind !== "T8NanoExport")) return;
    attached.add(node);
    if (kind === "T8NanoExport") addExport(node);
    else for (const spec of specs) addUpload(node, spec);
    if (kind === "T8NanoProject") describeProject(node);
    resize(node);
}

app.registerExtension({
    name: "t8star.NanoCode2video.Files",
    nodeCreated: attach,
    loadedGraphNode(node) {
        attach(node);
        resize(node);
    },
});
