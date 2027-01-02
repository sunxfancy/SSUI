"""Pinned HF metadata: source -> (repository, commit, path -> (bytes, LFS SHA256 or Git blob ID))."""

PRESETS = {
    "black-forest-labs/FLUX.2-klein-4B": (
        "black-forest-labs/FLUX.2-klein-4B", "e7b7dc27f91deacad38e78976d1f2b499d76a294", {
            "model_index.json": (446, "554a39bf1019138dd0b28809b745df8ef33657c8"),
            "scheduler/scheduler_config.json": (486, "7e53605e2643440b310fa554f087641893883c5f"),
            "text_encoder/config.json": (1536, "86f951d170cfd1fdc1c8a57a041e05c27b7b789b"),
            "text_encoder/generation_config.json": (214, "f5af93d0c7764fa38e3b1cd3aaba1b6307246d3b"),
            "text_encoder/model-00001-of-00002.safetensors": (4967215360, "8c0506e7f4936fa7e26183a4fd8da4e2bdbc5990ba64ae441f965d51228f36ea"),
            "text_encoder/model-00002-of-00002.safetensors": (3077766632, "82f2bd839378541b0557bfabaf37c7d3d637071fdcb73302dedd7cf61162ce07"),
            "text_encoder/model.safetensors.index.json": (32855, "b65d8063815c8679d85bb919337b36fae8de75cf"),
            "tokenizer/added_tokens.json": (707, "b54f9135e44c1e81047e8d05cb027af8bc039eed"),
            "tokenizer/chat_template.jinja": (4168, "01be9b307daa2d425f7c168c9fb145a286e0afb4"),
            "tokenizer/merges.txt": (1671853, "31349551d90c7606f325fe0f11bbb8bd5fa0d7c7"),
            "tokenizer/special_tokens_map.json": (613, "ac23c0aaa2434523c494330aeb79c58395378103"),
            "tokenizer/tokenizer.json": (11422654, "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"),
            "tokenizer/tokenizer_config.json": (5404, "ddaf69808214a44fdd26d3785b66c1367c78277a"),
            "tokenizer/vocab.json": (2776833, "4783fe10ac3adce15ac8f358ef5462739852c569"),
            "transformer/config.json": (541, "f21592ae2bc9f43052e78785bde7414f219ae369"),
            "transformer/diffusion_pytorch_model.safetensors": (7751109744, "9f29f9edcfdae452a653ffb51a534ca4decd389952c225724ff3b94042612a6e"),
            "vae/config.json": (821, "c3f38eb4c188a96a462519159356bd0fcc28cd14"),
            "vae/diffusion_pytorch_model.safetensors": (168120878, "ca70d2202afe6415bdbcb8793ba8cd99fd159cfe6192381504d6c4d3036e0f04"),
        }),
    "InvokeAI/flux_schnell::transformer/bnb_nf4/flux1-schnell-bnb_nf4.safetensors": (
        "InvokeAI/flux_schnell", "903e6040821e414eea855a788df1e412a7d31198", {
            "transformer/bnb_nf4/flux1-schnell-bnb_nf4.safetensors": (6693456272, "621dd1cd7d8ae63b3a13e8a2dde9c2e391a363343333e182a8f1cba1e291b848"),
        }),
    "InvokeAI/flux_dev::transformer/bnb_nf4/flux1-dev-bnb_nf4.safetensors": (
        "InvokeAI/flux_dev", "2b3ce48c5929c911bb464e34c3e6c3b6e58fb3d0", {
            "transformer/bnb_nf4/flux1-dev-bnb_nf4.safetensors": (6699220715, "3fc54553b0625d42e4313b0027bac86871b2d5d675b1adc0e85d87e3362b8b6c"),
        }),
    "InvokeAI/t5-v1_1-xxl::bnb_llm_int8": (
        "InvokeAI/t5-v1_1-xxl", "2bf7affd7c006520a5c6705600f6ea438ad16533", {
            "bnb_llm_int8/text_encoder_2/bnb_llm_int8_model.safetensors": (4898108072, "a9ea786ff6105e97572d4f3ea94677b178ded1bdf20244b2fcba59ae89f5c753"),
            "bnb_llm_int8/text_encoder_2/config.json": (782, "b00a8a6908682a2091f1194b81f220fd2b67c41c"),
            "bnb_llm_int8/tokenizer_2/special_tokens_map.json": (2543, "17ade346a1042cbe0c1436f5bedcbd85c099d582"),
            "bnb_llm_int8/tokenizer_2/spiece.model": (791656, "d60acb128cf7b7f2536e8f38a5b18a05535c9e14c7a355904270e15b0945ea86"),
            "bnb_llm_int8/tokenizer_2/tokenizer.json": (2424235, "21ed409afa3df5a822caa0fd5da30d13941f90b5"),
            "bnb_llm_int8/tokenizer_2/tokenizer_config.json": (20817, "b336fa236135e6c87e246485e4d69e415cc57da0"),
        }),
    "InvokeAI/clip-vit-large-patch14-text-encoder::bfloat16": (
        "InvokeAI/clip-vit-large-patch14-text-encoder", "fe3587b5e74953569ad1e46fa810d6d4681db71e", {
            "bfloat16/text_encoder/config.json": (613, "5ebd923ce51522c605f64ab3d26ea024672777b6"),
            "bfloat16/text_encoder/model.safetensors": (246144352, "893d67a23f4693ed42cdab4cbad7fe3e727cf59609c40da28a46b5470f9ed082"),
            "bfloat16/tokenizer/merges.txt": (524619, "76e821f1b6f0a9709293c3b6b51ed90980b3166b"),
            "bfloat16/tokenizer/special_tokens_map.json": (588, "cf0682d6de72c1547f41b4f6d7c59f62deffef94"),
            "bfloat16/tokenizer/tokenizer_config.json": (705, "180a4e1be2a7d0b38a44108d6f24f585f35147b1"),
            "bfloat16/tokenizer/vocab.json": (1059962, "469be27c5c010538f845f518c4f5e8574c78f7c8"),
        }),
    "black-forest-labs/FLUX.1-schnell::ae.safetensors": (
        "black-forest-labs/FLUX.1-schnell", "169573f54945f633efbe126a40a5676b4228363c", {
            "ae.safetensors": (335304388, "afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38"),
        }),
    "https://huggingface.co/cyberdelia/CyberRealistic/resolve/main/CyberRealistic_V4.1_FP16.safetensors": (
        "cyberdelia/CyberRealistic", "99827f96edd717dacb28c68560680c201c55df05", {
            "CyberRealistic_V4.1_FP16.safetensors": (2132651162, "41b6846108bfa99783b58b68f9e89b5c398e78304fbb129e83e1a4a5d39f5c5c"),
        }),
    "https://huggingface.co/cyberdelia/CyberRealistic_Negative/resolve/main/CyberRealistic_Negative_v3.pt": (
        "cyberdelia/CyberRealistic_Negative", "bafe36d0db0263c16fea1ad7dcdf634d14ce2ed3", {
            "CyberRealistic_Negative_v3.pt": (56356, "4cea22ec035332bdcdae5fc8fe427063dddfe3026ce66bf844484ca1436f5d61"),
        }),
    "stablediffusionapi/rev-animated": (
        "stablediffusionapi/rev-animated", "d4cb3fb6841e07adb2892c3d8a2df94c0012e0d8", {
            "feature_extractor/preprocessor_config.json": (520, "e0675735fd0052745f2f7b7291e4aa7859389998"),
            "model_index.json": (579, "60b5ff3e795beeb4b50965106727509cb05864d0"),
            "safety_checker/config.json": (4584, "77dc1888c73fc1c42e48e5f7d70b61d4f9264fa7"),
            "safety_checker/model.safetensors": (1215981832, "11cfe53105625af8c00faac32a430626641cce686454f3c39d837f14397d858b"),
            "scheduler/scheduler_config.json": (460, "3ef68f485a996223e3e9d777f96b3a75f511ea90"),
            "text_encoder/config.json": (612, "daef21893ff8273cb7d403c032a6516e1009fc64"),
            "text_encoder/model.safetensors": (492265880, "25dc3e3a878e6f3b9f9f79582993db42b9da19dcb17fb273f1eb1dcd0f813ad0"),
            "tokenizer/merges.txt": (524619, "76e821f1b6f0a9709293c3b6b51ed90980b3166b"),
            "tokenizer/special_tokens_map.json": (472, "2c2130b544c0c5a72d5d00da071ba130a9800fb2"),
            "tokenizer/tokenizer_config.json": (737, "2e8612a429492973fe60635b3f44a28b065cfac0"),
            "tokenizer/vocab.json": (1059962, "469be27c5c010538f845f518c4f5e8574c78f7c8"),
            "unet/config.json": (1547, "7b922c8ef09d51a58eea8c865feb668ca1fd5451"),
            "unet/diffusion_pytorch_model.safetensors": (3438167536, "5fcdf2d80f5e46ffa9b505588a6493489d96bc9f8d6820456b00b505f6444815"),
            "vae/config.json": (577, "dfd089d10af46742c906a19ba8950367d2acd6f1"),
            "vae/diffusion_pytorch_model.safetensors": (334643276, "062e2314ba02f674013822fba22cdfdc6fb119c06768480b2830e14010bf0611"),
        }),
    "Lykon/dreamshaper-8": (
        "Lykon/dreamshaper-8", "a7e52b98680b1ba8ff7bce97c7f9f2e2e5337917", {
            "feature_extractor/preprocessor_config.json": (520, "e0675735fd0052745f2f7b7291e4aa7859389998"),
            "model_index.json": (642, "9584de47e940a1cff5abd39f6348ea76895ca004"),
            "safety_checker/config.json": (796, "e4a1e17c03e6ed1d5205a5fb6e08b1d0d5822612"),
            "safety_checker/model.safetensors": (1215979664, "fb351a5ded815c3ff744968ad9c6b218d071b9d313d04f35e813b84b4c0ffde8"),
            "scheduler/scheduler_config.json": (614, "a63f334bd6446e1cd3d49f32dac82fd45d0fff53"),
            "text_encoder/config.json": (724, "8500de75f41891f1ebdf7c9e55aca67f39f6ddfe"),
            "text_encoder/model.safetensors": (492265168, "5cd76eb3ed326974cfd66795384e890742dfdb5a80f5f4e4cb1547d51ec75d86"),
            "tokenizer/merges.txt": (524619, "76e821f1b6f0a9709293c3b6b51ed90980b3166b"),
            "tokenizer/special_tokens_map.json": (472, "2c2130b544c0c5a72d5d00da071ba130a9800fb2"),
            "tokenizer/tokenizer_config.json": (737, "2e8612a429492973fe60635b3f44a28b065cfac0"),
            "tokenizer/vocab.json": (1059962, "469be27c5c010538f845f518c4f5e8574c78f7c8"),
            "unet/config.json": (1868, "f56ddd2e37ddc89a5b759fafd3f61b494088a087"),
            "unet/diffusion_pytorch_model.safetensors": (3438167536, "89b54dc332757e6fff8caef7399e8061833d7d668d42fdbcc02b3e366921c5a6"),
            "vae/config.json": (756, "784a450cb1ee4cd0d8e71e6a5c21eddb9016779e"),
            "vae/diffusion_pytorch_model.safetensors": (334643268, "a02c00c3ec17e99528f0ce53bcc508729ce9f9d3e653eb1cbc99a5da0030446f"),
        }),
    "https://huggingface.co/XpucT/Deliberate/resolve/main/Deliberate_v5.safetensors": (
        "XpucT/Deliberate", "740b11ddb4d7999a37069b4c5a3f3f3aeee97644", {
            "Deliberate_v5.safetensors": (2132625894, "636fe404e3fd0c612ea3f2bd5d6f66fe8f005c026fac4fb54ee5c811ecd0da2c"),
        }),
    "RunDiffusion/Juggernaut-XL-v9": (
        "RunDiffusion/Juggernaut-XL-v9", "cf419233522daa0b9ea36c3aff98fa2cab1fb0fb", {
            "model_index.json": (667, "b9f3d02258e5e525ad2762cc4a7a3ff0dc68f9e7"),
            "scheduler/scheduler_config.json": (496, "314728caf3bf70369105692a562b4eb0695cd4ec"),
            "text_encoder/config.json": (565, "ee080c71f6e52e8c865f0ce11545603ffc96378c"),
            "text_encoder/model.fp16.safetensors": (246144152, "698656aa4f452e1f8f38287240054a9b8d339b3051ec17d77d63bdb5605db01a"),
            "text_encoder_2/config.json": (575, "c37f01f079566bc3fcec2f39e4ac5daa444840ab"),
            "text_encoder_2/model.fp16.safetensors": (1389382176, "9962c194f50a9c580ebe573f2a4756d76dcd29abe15bffb0a5905509eb6a8dda"),
            "tokenizer/merges.txt": (524619, "76e821f1b6f0a9709293c3b6b51ed90980b3166b"),
            "tokenizer/special_tokens_map.json": (588, "cf0682d6de72c1547f41b4f6d7c59f62deffef94"),
            "tokenizer/tokenizer_config.json": (705, "180a4e1be2a7d0b38a44108d6f24f585f35147b1"),
            "tokenizer/vocab.json": (1059962, "469be27c5c010538f845f518c4f5e8574c78f7c8"),
            "tokenizer_2/merges.txt": (524619, "76e821f1b6f0a9709293c3b6b51ed90980b3166b"),
            "tokenizer_2/special_tokens_map.json": (462, "97c049e4778fa8675a5a836ee0c6b1d808ee2edf"),
            "tokenizer_2/tokenizer_config.json": (856, "f4299b251265219ef1369503c04d837bd9528f0a"),
            "tokenizer_2/vocab.json": (1059962, "469be27c5c010538f845f518c4f5e8574c78f7c8"),
            "unet/config.json": (1778, "cee677f4253b72ed8ac7b6380f087fd08cf733ea"),
            "unet/diffusion_pytorch_model.fp16.safetensors": (5135149760, "cf1ee18eb36712683f50c1e674634875e2adf7413d7492d5f9aa7e69e1a8c17a"),
            "vae/config.json": (607, "5f217e408a879cda4d71ab25f8a27d41b49c7db7"),
            "vae/diffusion_pytorch_model.fp16.safetensors": (167335342, "6353737672c94b96174cb590f711eac6edf2fcce5b6e91aa9d73c5adc589ee48"),
        }),
    "Lykon/dreamshaper-xl-v2-turbo": (
        "Lykon/dreamshaper-xl-v2-turbo", "f70ad5bce436c640d23fc02cd0a6ccc787280b6e", {
            "model_index.json": (671, "c4971ec3f753cbdc0dcf0021d8f29bc84ba0ea7f"),
            "scheduler/scheduler_config.json": (558, "fc79d9b7d87cc4422536aa872b855f2341001d15"),
            "text_encoder/config.json": (560, "5e5371d776ace0d73c7d9502d12b050cf32f5988"),
            "text_encoder/model.safetensors": (492265168, "b228224841aae8307e93b49b58ef42451d9be2b1b1883dc2b6caba64ce9aa499"),
            "text_encoder_2/config.json": (570, "5429d7a70b8b88e8c8e4806afac10427ab88127f"),
            "text_encoder_2/model.safetensors": (2778702264, "f8fa6edb5d2ab515a166410aeeb3d0d6517ba488d5aee10fe1b90ea45356e8e7"),
            "tokenizer/merges.txt": (524619, "76e821f1b6f0a9709293c3b6b51ed90980b3166b"),
            "tokenizer/special_tokens_map.json": (588, "cf0682d6de72c1547f41b4f6d7c59f62deffef94"),
            "tokenizer/tokenizer_config.json": (705, "180a4e1be2a7d0b38a44108d6f24f585f35147b1"),
            "tokenizer/vocab.json": (1059962, "469be27c5c010538f845f518c4f5e8574c78f7c8"),
            "tokenizer_2/merges.txt": (524619, "76e821f1b6f0a9709293c3b6b51ed90980b3166b"),
            "tokenizer_2/special_tokens_map.json": (462, "97c049e4778fa8675a5a836ee0c6b1d808ee2edf"),
            "tokenizer_2/tokenizer_config.json": (856, "f4299b251265219ef1369503c04d837bd9528f0a"),
            "tokenizer_2/vocab.json": (1059962, "469be27c5c010538f845f518c4f5e8574c78f7c8"),
            "unet/config.json": (1773, "ae0e13ab9e256164d01be6cadae046b03a3e1a07"),
            "unet/diffusion_pytorch_model.safetensors": (10270077736, "cb568ca3ca7e2590291a70ac317c3859d9011dccf1313659ded3d1134349ab43"),
            "vae/config.json": (602, "e9b208cce788aac2a8b78350d8273d8f76157de4"),
            "vae/diffusion_pytorch_model.safetensors": (334643268, "4e75c862029ca1d27e695de534a3f27aaf369db6cb7c915fec271260eb4f458a"),
        }),
    "madebyollin/sdxl-vae-fp16-fix": (
        "madebyollin/sdxl-vae-fp16-fix", "207b116dae70ace3637169f1ddd2434b91b3a8cd", {
            "config.json": (631, "a0fc2b4620b60f1e599418c4de1c3d5e45db875a"),
            "diffusion_pytorch_model.safetensors": (334643238, "1b909373b28f2137098b0fd9dbc6f97f8410854f31f84ddc9fa04b077b0ace2c"),
        }),
}
