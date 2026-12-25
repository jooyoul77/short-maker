import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import lookup
G, S = "GeometryNodeTree", "ShaderNodeTree"
def test_real_sockets():
    assert lookup.has_socket(G, "GeometryNodeMeshCube", "Size")
    assert lookup.has_socket(S, "ShaderNodeBsdfPrincipled", "Base Color")
    assert lookup.has_socket(S, "ShaderNodeBsdfPrincipled", "BSDF", "outputs")
def test_hallucinated_rejected():
    assert not lookup.has_socket(S, "ShaderNodeBsdfPrincipled", "Specular")      # 4.x 에서 이름 변경(Specular IOR Level)
    assert not lookup.has_socket(G, "GeometryNodeMeshCube", "Radius")
    assert lookup.sockets(G, "GeometryNodeNoSuchThing") is None
def test_version():
    assert lookup.load()["blender"].startswith("5.2")
