import React from 'react';
import { Button, Callout, Icon, NonIdealState, Tag } from '@blueprintjs/core';
import { IComponent } from '../IComponent';
import { ComponentRegister, registerComponent } from '../ComponentsManager';
import './MeshArtifact.css';
import { MeshPreview } from './MeshPreview';

type MeshQuality = { parts: number; quads: number; removed_zero_area_faces: number; regularized_faces: number;
    degenerate_export_triangles: number; boundary_edges: number; boundary_edges_away_from_input: number; nonmanifold_edges: number };
type TriangleReport = {
    gpu: string; generation_seconds: number; peak_allocated_bytes: number;
    topology: {
        vertices: number; faces: number; boundary_edges: number; nonmanifold_edges: number;
        duplicate_faces: number; degenerate_faces: number; winding_consistent: boolean; watertight: boolean;
    };
};

function TriangleQuality({ report }: { report: TriangleReport }) {
    const t = report.topology;
    const invalid = t.nonmanifold_edges || t.duplicate_faces || t.degenerate_faces || !t.winding_consistent;
    return <div className="mesh-quality">
        <div><Tag minimal intent={invalid ? 'danger' : t.watertight ? 'success' : 'warning'}>
            {t.watertight ? '封闭网格' : '非封闭网格'}
        </Tag> {t.vertices} 个顶点 · {t.faces} 个三角面</div>
        <span>{report.gpu} · 生成 {report.generation_seconds.toFixed(2)} 秒 · 峰值分配 {(report.peak_allocated_bytes / 2 ** 30).toFixed(2)} GiB</span>
        <span>非流形边 {t.nonmanifold_edges} · 重复面 {t.duplicate_faces} · 退化面 {t.degenerate_faces} · 绕序{t.winding_consistent ? '一致' : '不一致'}</span>
        {t.boundary_edges > 0 && <Callout compact intent="warning">
            检测到 {t.boundary_edges} 条边界边，未自动封口。
        </Callout>}
    </div>;
}

type MeshPayload = { path?: string; format?: string; preview_path?: string; artifacts?: Record<string, string>; quality?: MeshQuality | TriangleReport };

class MeshArtifact extends IComponent<{}, { payload?: MeshPayload }> {
    protected persistedFields: 'payload'[] = ['payload'];
    state: { payload?: MeshPayload } = {};

    override onUpdate(payload: MeshPayload) {
        this.setState({ payload });
    }

    override render() {
        const path = this.state.payload?.path;
        if (!path) return <NonIdealState icon="cube" title="等待 3D 模型" description="运行后可在这里打开或下载 GLB 文件。" />;
        const url = '/file?path=' + encodeURIComponent(path);
        const quality = this.state.payload?.quality;
        return <div className="mesh-artifact">
            {this.state.payload?.preview_path && <MeshPreview key={this.state.payload.preview_path} path={this.state.payload.preview_path} />}
            {quality && ('topology' in quality ? <TriangleQuality report={quality} /> : <div className="mesh-quality">
                <Tag minimal intent={quality.degenerate_export_triangles ? 'danger' : 'success'}>
                    {quality.parts} 个部件 · {quality.quads} 个四边面 · 退化三角面 {quality.degenerate_export_triangles}
                </Tag>
                <span>已移除 {quality.removed_zero_area_faces} 个零面积面，修复 {quality.regularized_faces} 个塌缩面。</span>
                {quality.boundary_edges > 0 && <Callout compact intent="warning" title="开放边界检查">
                    保留 {quality.boundary_edges} 条开放边界，未自动封口。
                    {quality.boundary_edges_away_from_input > 0 && `其中 ${quality.boundary_edges_away_from_input} 条与输入边界距离较大，请查看报告。`}
                </Callout>}
            </div>)}
            <div className="mesh-artifact-mark"><Icon icon="cube" size={34} /></div>
            <div className="mesh-artifact-copy">
                <strong>{path.split(/[\\/]/).pop()}</strong>
                <span>{path}</span>
                <Tag minimal icon="box">{(this.state.payload?.format || 'glb').toUpperCase()}</Tag>
            </div>
            <div className="mesh-artifact-actions">
                {Object.entries(this.state.payload?.artifacts || {}).map(([name, file]) =>
                    <a key={name} href={'/file?path=' + encodeURIComponent(file)} download>{name}</a>)}
                <Button icon="document-open" onClick={() => window.open(url, '_blank')}>打开</Button>
                <Button icon="download" intent="primary" onClick={() => {
                    const link = document.createElement('a'); link.href = url; link.download = ''; link.click();
                }}>下载</Button>
            </div>
        </div>;
    }
}

registerComponent({ name: 'MeshArtifact', type: 'ssui.base.Mesh', port: 'output', component: MeshArtifact } as ComponentRegister);

export { MeshArtifact };
