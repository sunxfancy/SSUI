import { renderToStaticMarkup } from 'react-dom/server';
import '../src/components/InternalComponents';
import { resolveComponent, getComponentsByType } from '../src/components/ComponentsManager';
import { BvhMeshImagePicker, BvhMeshImageUploader } from '../src/components/Loader/Pixal3DLoader';
import { MeshArtifact } from '../src/components/Mesh/MeshArtifact';

jest.mock('../src/Message', () => ({ Message: jest.fn() }));

describe('BvhMesh workflow UI', () => {
    it.each(['C:\\examples\\workflow-bvhmesh.py', '/examples/advance/workflow-bvhmesh.py'])(
        'keeps alpha for %s', script_path => {
            const context = { name: 'ImageUploader', type: 'ssui.base.Image', port: 'input', root_path: '', script_path };
            const editor = resolveComponent('ImageUploader', context);
            expect(editor?.component).toBe(BvhMeshImageUploader);
            const uploader = new BvhMeshImageUploader({ script_path });
            uploader.state = { image: '/chair.png', uploading: false, error: null };
            expect(uploader.onExecute()).toEqual({
                function: 'ssui_3dmodel.Pixal3D.LoadPixal3DImage', params: { path: '/chair.png' },
            });
            expect(resolveComponent('ImagePicker', { ...context, name: 'ImagePicker' })?.component).toBe(BvhMeshImagePicker);
            const picker = new BvhMeshImagePicker(context);
            picker.state = { selected_image: '/chair.png', available_images: ['/chair.png'] };
            expect(picker.onExecute()).toEqual(uploader.onExecute());
            expect(renderToStaticMarkup(uploader.render())).toContain('透明背景 PNG');
        });

    it('renders preview, topology, memory and download links for a non-watertight chair', () => {
        expect(getComponentsByType('ssui.base.Mesh', 'output')[0].component).toBe(MeshArtifact);
        const panel = new MeshArtifact({});
        panel.state = { payload: {
            path: '/chair.glb', preview_path: '/preview.json',
            artifacts: { OBJ: '/chair.obj', JSON: '/chair.json' },
            quality: { gpu: 'R9700', generation_seconds: 27.48, peak_allocated_bytes: 6828589568,
                topology: { vertices: 1212, faces: 2145, boundary_edges: 283, nonmanifold_edges: 0,
                    duplicate_faces: 0, degenerate_faces: 0, winding_consistent: true, watertight: false } },
        } };
        const html = renderToStaticMarkup(panel.render());
        for (const word of ['canvas', '非封闭网格', '2145 个三角面', '283 条边界边', '6.36 GiB',
            '27.48 秒', '%2Fchair.obj', '%2Fchair.json']) expect(html).toContain(word);
        expect(html).not.toContain('四边面');
    });
});
