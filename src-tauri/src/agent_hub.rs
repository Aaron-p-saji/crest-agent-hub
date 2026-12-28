//! Local-only Python adapter bridge. The user must explicitly choose a response.
use serde_json::{json, Value};
use std::{fs, io::Write, path::PathBuf, time::{SystemTime, UNIX_EPOCH}};
use tauri::{AppHandle, Manager};
fn root() -> Result<PathBuf, String> {
    std::env::var_os("LOCALAPPDATA").map(|p| PathBuf::from(p).join("CrestAgentHub").join("mailbox")).ok_or("Windows local app data unavailable".into())
}
fn read(name: &str) -> Option<Value> {
    let p = root().ok()?.join(name);
    if fs::metadata(&p).ok()?.len() > 1_048_576 { return None; }
    serde_json::from_slice(&fs::read(p).ok()?).ok()
}
fn now() -> f64 { SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs_f64() }
#[tauri::command]
pub fn agent_hub_snapshot() -> Value {
    let mut v = read("snapshot.json").filter(|v| v["time"].as_f64().is_some_and(|t| now()-t >= 0.0 && now()-t < 8.0)).unwrap_or(json!({"working":0,"waiting":0,"pending":[],"active":[],"completed":[],"connections":{},"attention":"","notice":"","online":false}));
    v["online"] = json!(v["time"].is_number());
    v["setup"] = read("setup.json").unwrap_or(Value::Null);
    v
}
#[cfg(target_os="windows")]
fn launch(app: &AppHandle, mode: &str, arg: &str) -> Result<(), String> {
    use std::os::windows::process::CommandExt;
    let resource=app.path().resource_dir().map_err(|e|e.to_string())?.join("agent-hub").join("bridge.py");
    if !resource.is_file() { return Err("Agent Hub resources not found".into()); }
    let mut errors=Vec::new();
    for exe in ["python.exe", "py.exe"] {
        match std::process::Command::new(exe).arg(&resource).arg(mode).arg(arg).creation_flags(0x08000000).spawn() {
            Ok(_) => return Ok(()),
            Err(e) => errors.push(e.to_string()),
        }
    }
    Err(format!("Python 3 required: {}",errors.join("; ")))
}
#[cfg(not(target_os="windows"))]
fn launch(_: &AppHandle, _: &str, _: &str) -> Result<(),String> { Err("Agent Hub currently supports Windows only".into()) }
#[tauri::command]
pub fn agent_hub_start(app: AppHandle) -> Result<(),String> { launch(&app,"run",&std::process::id().to_string()) }
#[tauri::command]
pub fn agent_hub_setup(app: AppHandle, mode: String) -> Result<(),String> {
    if !matches!(mode.as_str(),"inline"|"notify"|"remove") { return Err("Invalid setup mode".into()); }
    launch(&app,"setup",&mode)
}
#[tauri::command]
pub fn agent_hub_action(id: String, action: String, index: Option<u32>, value: Option<String>) -> Result<(),String> {
    if id.len()!=32 || !id.bytes().all(|b|b.is_ascii_hexdigit() && !b.is_ascii_uppercase()) || !matches!(action.as_str(),"go"|"session-go"|"completed-ok"|"approve"|"deny"|"choice"|"choices-send"|"answer") || value.as_ref().is_some_and(|v|v.len()>16000) || index.is_some_and(|i|i>=5) { return Err("Invalid request action".into()); }
    let snap=agent_hub_snapshot();
    if snap["online"]!=true { return Err("Agent bridge offline".into()); }
    let found=["pending","active","completed"].iter().any(|k|snap[*k].as_array().is_some_and(|rows|rows.iter().any(|r|r["id"].as_str()==Some(id.as_str()))));
    if !found { return Err("Request is no longer pending".into()); }
    let dir=root()?.join("commands");
    let stamp=SystemTime::now().duration_since(UNIX_EPOCH).map_err(|e|e.to_string())?.as_nanos();
    let path=dir.join(format!("{stamp}-{id}.tmp"));
    let mut f=fs::OpenOptions::new().write(true).create_new(true).open(&path).map_err(|e|e.to_string())?;
    f.write_all(json!({"id":id,"action":action,"index":index,"value":value}).to_string().as_bytes()).map_err(|e|e.to_string())?;
    drop(f);
    fs::rename(&path,path.with_extension("json")).map_err(|e|e.to_string())
}
