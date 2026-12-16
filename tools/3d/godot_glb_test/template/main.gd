extends Node3D
# Generic game-engine test for an animated .glb: walk-type clip on a circle, then run-type clip, then 10 copies.
# Writes shots/*.jpg and shots/report.txt (load time, clips, size, triangles, fps).
var cat: Node3D
var ap: AnimationPlayer
var cam: Camera3D
var t := 0.0
var phase := 0
var shot_i := 0
var walk_name := ""
var run_name := ""
var length := 1.0
var log := []
var fps_samples := {}
var extra := []
var angle := 0.0

func _ready():
	var env := WorldEnvironment.new(); var e := Environment.new()
	e.background_mode = Environment.BG_COLOR; e.background_color = Color(0.72, 0.82, 0.9)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.ambient_light_color = Color(0.6, 0.62, 0.65); e.ambient_light_energy = 0.8
	e.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.environment = e; add_child(env)
	var sun := DirectionalLight3D.new(); sun.rotation_degrees = Vector3(-50, 30, 0); sun.shadow_enabled = true; add_child(sun)
	var g := MeshInstance3D.new(); var pm := PlaneMesh.new(); pm.size = Vector2(60, 60); g.mesh = pm
	var gm := StandardMaterial3D.new(); gm.albedo_color = Color(0.45, 0.58, 0.38); g.material_override = gm; add_child(g)
	var t0 := Time.get_ticks_msec()
	var ps: PackedScene = load("res://cat.glb")
	cat = ps.instantiate(); add_child(cat)
	log.append("load_ms=%d" % (Time.get_ticks_msec() - t0))
	ap = cat.find_child("AnimationPlayer", true, false)
	log.append("anims=%s" % [ap.get_animation_list() if ap else "NONE"])
	if ap:
		for n in ap.get_animation_list():
			var a := ap.get_animation(n); a.loop_mode = Animation.LOOP_LINEAR
			log.append("  %s len=%.3f tracks=%d" % [n, a.length, a.get_track_count()])
			if n.to_lower().contains("walk"): walk_name = n
			if n.to_lower().contains("run"): run_name = n
	if ap and walk_name == "" and ap.get_animation_list().size() > 0: walk_name = ap.get_animation_list()[0]
	if run_name == "": run_name = walk_name
	var aabb := _aabb(cat)
	length = max(aabb.size.x, aabb.size.z)
	log.append("aabb=%s length=%.3f" % [aabb, length])
	var tris := 0
	for m in cat.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = m.mesh
		for s in mesh.get_surface_count():
			var arr = mesh.surface_get_arrays(s)
			var idx = arr[Mesh.ARRAY_INDEX]
			tris += (idx.size() if idx else arr[Mesh.ARRAY_VERTEX].size()) / 3
	log.append("tris=%d meshes=%d" % [tris, cat.find_children("*", "MeshInstance3D", true, false).size()])
	cam = Camera3D.new(); cam.fov = 40; add_child(cam)
	if ap and walk_name != "": ap.play(walk_name)

func _aabb(n: Node) -> AABB:
	var r := AABB(); var first := true
	for m in n.find_children("*", "MeshInstance3D", true, false):
		var b: AABB = m.global_transform * m.get_aabb()
		if first: r = b; first = false
		else: r = r.merge(b)
	return r

func _process(dt):
	t += dt
	var speed := 0.0
	if phase == 0:   # walk circle
		speed = length * 0.55
	elif phase == 1: # run circle
		speed = length * 2.6
	if phase <= 1:
		var radius := length * 3.0
		angle += speed / radius * dt
		var p := Vector3(cos(angle), 0, sin(angle)) * radius
		cat.position = p
		# head is toward -Y in blender => -Z? glTF converts; face along tangent
		var tangent := Vector3(-sin(angle), 0, cos(angle))
		cat.look_at(p - tangent, Vector3.UP)  # model forward = +Z after import (checked by shot)
		cam.position = p + Vector3(length * 1.6, length * 0.7, length * 2.2).rotated(Vector3.UP, -angle)
		cam.look_at(p + Vector3(0, length * 0.25, 0), Vector3.UP)
	var key := "p%d" % phase
	if not fps_samples.has(key): fps_samples[key] = []
	fps_samples[key].append(Engine.get_frames_per_second())
	if phase <= 1 and fmod(t, 1.0) < dt and t > 0.5:
		_shot("%s_%02d" % ["walk" if phase == 0 else "run", shot_i]); shot_i += 1
	if phase == 0 and t > 4.0:
		phase = 1; t = 0; shot_i = 0
		if run_name != "": ap.play(run_name, 0.25)
	elif phase == 1 and t > 3.0:
		phase = 2; t = 0
		ap.play(walk_name)
		var ps: PackedScene = load("res://cat.glb")
		for i in 9:
			var c := ps.instantiate(); add_child(c)
			c.position = Vector3((i % 3 - 1) * length * 1.5, 0, (i / 3 + 1) * length * 1.5)
			var a2: AnimationPlayer = c.find_child("AnimationPlayer", true, false)
			a2.play(walk_name if i % 2 == 0 else run_name)
		cat.position = Vector3.ZERO
		cam.position = Vector3(0, length * 3.5, length * 7.5); cam.look_at(Vector3(0, 0, length * 2.5), Vector3.UP)
	elif phase == 2 and t > 3.0:
		_shot("ten_cats")
		for k in fps_samples:
			var arr: Array = fps_samples[k]; arr = arr.slice(int(arr.size() * 0.3))
			var s := 0.0
			for v in arr: s += v
			log.append("fps_%s=%.1f" % [k, s / max(1, arr.size())])
		log.append("renderer=%s" % RenderingServer.get_video_adapter_name())
		var f := FileAccess.open("res://shots/report.txt", FileAccess.WRITE)
		f.store_string("\n".join(log)); f.close()
		print("\n".join(log))
		get_tree().quit()

func _shot(name):
	var img := get_viewport().get_texture().get_image()
	img.save_jpg("res://shots/%s.jpg" % name, 0.85)
