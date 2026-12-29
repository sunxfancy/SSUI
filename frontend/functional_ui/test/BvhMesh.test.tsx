import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { FunctionalUI } from '../src/ui/functional/FunctionalUI';

it('uploads an alpha image and submits BvhMesh controls, then shows the mesh and downloads', async () => {
    if (!globalThis.localStorage) vi.stubGlobal('localStorage', { clear: vi.fn() });
    const name = 'img2mesh_bvhmesh';
    let submitted: any;
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
        switch (new URL(String(url), location.href).pathname) {
            case '/api/script': return Response.json({ root_path: '/project', functions: {
                [name]: { params: { image: 'ssui.base.Image' }, returns: ['ssui.base.Mesh'] },
            } });
            case '/api/prepare': return Response.json({ 'Generate BvhMesh': {
                seed: { controller: 'Random', default: 42, args: {} },
                steps: { controller: 'Slider', default: 25, args: { min: 1, max: 100, step: 1 } },
            } });
            case '/files/upload': return Response.json({ success: true, path: '/input/chair.png' });
            case '/api/execute':
                submitted = JSON.parse(String(init?.body));
                return Response.json([{ type: 'mesh', path: '/out/chair.glb', preview_path: '/out/preview.json',
                    artifacts: { OBJ: '/out/chair.obj', JSON: '/out/chair.json' } }]);
            case '/file': return Response.json([]);
            case '/files/canvas':
            case '/files/image': return Response.json([]);
            default: throw Error(String(url));
        }
    });
    render(<FunctionalUI path="/project/workflow-bvhmesh.py" autoOpenDetails />);
    const upload = await screen.findByLabelText('Upload image');
    fireEvent.change(upload, { target: { files: [new File(['png'], 'chair.png', { type: 'image/png' })] } });
    await screen.findByAltText('preview');
    await screen.findByText('Generate BvhMesh');
    fireEvent.click(screen.getByLabelText('运行 ' + name));
    await waitFor(() => expect(submitted).toBeDefined());
    expect(submitted.params.image).toEqual({ function: 'ssui_3dmodel.Pixal3D.LoadPixal3DImage', params: { path: '/input/chair.png' } });
    expect(submitted.details['Generate BvhMesh']).toMatchObject({ steps: 25, seed: expect.any(Number) });
    expect(await screen.findByText('chair.glb')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'OBJ' })).toHaveAttribute('download');
    expect(screen.getByRole('link', { name: 'JSON' })).toHaveAttribute('download');
});
