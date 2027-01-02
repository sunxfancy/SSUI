"""Pinned video assets. Each local name maps to remote name, bytes and LFS SHA256 or Git blob SHA1."""
FILES = {
  "wan21": [
    [
      "Wan-AI/Wan2.1-T2V-1.3B",
      "37ec512624d61f7aa208f7ea8140a131f93afc9a",
      {
        "Wan2.1_VAE.pth": [
          "Wan2.1_VAE.pth",
          507609880,
          "38071ab59bd94681c686fa51d75a1968f64e470262043be31f7a094e442fd981"
        ],
        "diffusion_pytorch_model.safetensors": [
          "diffusion_pytorch_model.safetensors",
          5676070424,
          "96b6b242ca1c2f24e9d02cd6596066fab6d310e2d7538f33ae267cb18d957e8f"
        ],
        "google/umt5-xxl/special_tokens_map.json": [
          "google/umt5-xxl/special_tokens_map.json",
          6623,
          "14855e7052ffbb595057dfd791d293c1c940db2c"
        ],
        "google/umt5-xxl/spiece.model": [
          "google/umt5-xxl/spiece.model",
          4548313,
          "e3909a67b780650b35cf529ac782ad2b6b26e6d1f849d3fbb6a872905f452458"
        ],
        "google/umt5-xxl/tokenizer.json": [
          "google/umt5-xxl/tokenizer.json",
          16837417,
          "6e197b4d3dbd71da14b4eb255f4fa91c9c1f2068b20a2de2472967ca3d22602b"
        ],
        "google/umt5-xxl/tokenizer_config.json": [
          "google/umt5-xxl/tokenizer_config.json",
          61728,
          "4e1cc1cd85599ce0b47fd0a746af188fe4043ff2"
        ],
        "models_t5_umt5-xxl-enc-bf16.pth": [
          "models_t5_umt5-xxl-enc-bf16.pth",
          11361920418,
          "7cace0da2b446bbbbc57d031ab6cf163a3d59b366da94e5afe36745b746fd81d"
        ]
      }
    ]
  ],
  "wan22": [
    [
      "Wan-AI/Wan2.2-TI2V-5B",
      "921dbaf3f1674a56f47e83fb80a34bac8a8f203e",
      {
        "Wan2.2_VAE.pth": [
          "Wan2.2_VAE.pth",
          2818839170,
          "20eb789667fa5e60e7516bf509512f6cb61f01b0aa0695eadaea930c13892b36"
        ],
        "diffusion_pytorch_model-00001-of-00003.safetensors": [
          "diffusion_pytorch_model-00001-of-00003.safetensors",
          9825014472,
          "720b06c4ade5e87c1246bba8ac95b664c638749cd9b102cf84d823bb44c026a1"
        ],
        "diffusion_pytorch_model-00002-of-00003.safetensors": [
          "diffusion_pytorch_model-00002-of-00003.safetensors",
          9995661736,
          "09ec5ef720d8396f6cfa51fbdcbdb2327e37722afd6e89fd38f1e7e5e782c283"
        ],
        "diffusion_pytorch_model-00003-of-00003.safetensors": [
          "diffusion_pytorch_model-00003-of-00003.safetensors",
          178558176,
          "6306f7894c345de9093ad588771c2abfaeb668a81f7a6d9a918bd26ba3568e49"
        ],
        "models_t5_umt5-xxl-enc-bf16.pth": [
          "models_t5_umt5-xxl-enc-bf16.pth",
          11361920418,
          "7cace0da2b446bbbbc57d031ab6cf163a3d59b366da94e5afe36745b746fd81d"
        ]
      }
    ]
  ],
  "a14t": [
    [
      "Wan-AI/Wan2.2-T2V-A14B",
      "c8c270b13ee05bfa474194ac9fb07a5868a97cea",
      {
        "Wan2.1_VAE.pth": [
          "Wan2.1_VAE.pth",
          507609880,
          "38071ab59bd94681c686fa51d75a1968f64e470262043be31f7a094e442fd981"
        ],
        "high_noise_model/diffusion_pytorch_model-00001-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00001-of-00006.safetensors",
          9992481544,
          "cb58f36df7e604c6e7b0df80a3f6f9b72c77695e581e19985fc3a0e6732ba1e2"
        ],
        "high_noise_model/diffusion_pytorch_model-00002-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00002-of-00006.safetensors",
          9943937936,
          "6719620a0feb4553d0306296ba4fad7d6d3b70b666fcbd02ad41fd21df3ab6af"
        ],
        "high_noise_model/diffusion_pytorch_model-00003-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00003-of-00006.safetensors",
          9943979184,
          "0eb7864481499e65698ab94ddfad00e1289960b9f1a45aed6530ba6701859513"
        ],
        "high_noise_model/diffusion_pytorch_model-00004-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00004-of-00006.safetensors",
          9839059744,
          "8646c9af94dbb2917380dbb6c2ba7fa34332566f2f9f0f508750e377fdad8e0a"
        ],
        "high_noise_model/diffusion_pytorch_model-00005-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00005-of-00006.safetensors",
          9839059744,
          "743ca2839d8339eeac1419de9bcfb6f02d4eab4264b01db6d4970047ae9385d0"
        ],
        "high_noise_model/diffusion_pytorch_model-00006-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00006-of-00006.safetensors",
          7595559224,
          "78e445e6ca232fb2b8669673b8f7e2f607f84b12e0489429577e8aea624ad7c1"
        ],
        "low_noise_model/diffusion_pytorch_model-00001-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00001-of-00006.safetensors",
          9992481544,
          "f2a6df8981742260b3f2cd8b51a276eb0ffa0332c9bbbadc3d625f269096f01c"
        ],
        "low_noise_model/diffusion_pytorch_model-00002-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00002-of-00006.safetensors",
          9943937936,
          "ea3998b0b394ede1df6c8cb9ea44f1bed0d3d7018bd8113baca9ff74e100b5d9"
        ],
        "low_noise_model/diffusion_pytorch_model-00003-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00003-of-00006.safetensors",
          9943979184,
          "e1222162ecdc5a8bb4815f78ae42951cdc3e50a3fe41d8f592462d28f8638681"
        ],
        "low_noise_model/diffusion_pytorch_model-00004-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00004-of-00006.safetensors",
          9839059744,
          "9fdd1165fe0c5efd87036b3722e69f1d2004bd27396905a997afb7ddf7f22edf"
        ],
        "low_noise_model/diffusion_pytorch_model-00005-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00005-of-00006.safetensors",
          9839059744,
          "04909e9fa1f15de79851230c7f223a0c96fcfd629bdd914b21c9344cec63c78a"
        ],
        "low_noise_model/diffusion_pytorch_model-00006-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00006-of-00006.safetensors",
          7595559224,
          "7a481d5adcc53ed3ae8b3222b4c4ee63bac6703dae9ff6c62a7d52e546c88809"
        ],
        "models_t5_umt5-xxl-enc-bf16.pth": [
          "models_t5_umt5-xxl-enc-bf16.pth",
          11361920418,
          "7cace0da2b446bbbbc57d031ab6cf163a3d59b366da94e5afe36745b746fd81d"
        ]
      }
    ]
  ],
  "a14i": [
    [
      "Wan-AI/Wan2.2-I2V-A14B",
      "206a9ee1b7bfaaf8f7e4d81335650533490646a3",
      {
        "Wan2.1_VAE.pth": [
          "Wan2.1_VAE.pth",
          507609880,
          "38071ab59bd94681c686fa51d75a1968f64e470262043be31f7a094e442fd981"
        ],
        "high_noise_model/diffusion_pytorch_model-00001-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00001-of-00006.safetensors",
          9994119944,
          "aeea563f9d38ec434b6761c497027ed2843220ee3efaf8c92c815255ade955e3"
        ],
        "high_noise_model/diffusion_pytorch_model-00002-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00002-of-00006.safetensors",
          9943937936,
          "fe3b3fcab2b50ff967d971eafbf45e24269c66adacc0881fd6e7f72cd24051e8"
        ],
        "high_noise_model/diffusion_pytorch_model-00003-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00003-of-00006.safetensors",
          9943979184,
          "c5d7ddaae0ef24ab452d852a7a53dde7bdad598cd8542e6824e65b0666f39e7f"
        ],
        "high_noise_model/diffusion_pytorch_model-00004-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00004-of-00006.safetensors",
          9839059744,
          "4e954c73022c0c8cfc09ebe1ad9aa069571af0c8954c0ed3a6b77c5c3d6b542d"
        ],
        "high_noise_model/diffusion_pytorch_model-00005-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00005-of-00006.safetensors",
          9839059744,
          "7c7328fa67ab849427db27145740a3b6531f915ae05f08c0b77c356fd1120be3"
        ],
        "high_noise_model/diffusion_pytorch_model-00006-of-00006.safetensors": [
          "high_noise_model/diffusion_pytorch_model-00006-of-00006.safetensors",
          7595559224,
          "a95d645bfdac3bf13f96d52299fac1a416c7a3bc8741a3ea58e5b7fd0eb3505f"
        ],
        "low_noise_model/diffusion_pytorch_model-00001-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00001-of-00006.safetensors",
          9994119944,
          "1127e3dea8c08cd746e36d1a7047a3197449adf13d90725ae0a276aeccaf8521"
        ],
        "low_noise_model/diffusion_pytorch_model-00002-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00002-of-00006.safetensors",
          9943937936,
          "8250fff242339c31ccb55236e3e1cc25566a2c1d777d1833f3231391fd7d0006"
        ],
        "low_noise_model/diffusion_pytorch_model-00003-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00003-of-00006.safetensors",
          9943979184,
          "d0f75d2f41fdab239dbc0624c13ca1c56d79196f2aa0ac57f5f5c68cb53220ea"
        ],
        "low_noise_model/diffusion_pytorch_model-00004-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00004-of-00006.safetensors",
          9839059744,
          "aa6119d3ebf5bae827a1fe19dc8e7cba9dbc5f798635a49f80cc0629ed8a74bf"
        ],
        "low_noise_model/diffusion_pytorch_model-00005-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00005-of-00006.safetensors",
          9839059744,
          "686cedb30b1696e1ba7034c9287cf1e96471aa997815bb6c183dff9fc7994663"
        ],
        "low_noise_model/diffusion_pytorch_model-00006-of-00006.safetensors": [
          "low_noise_model/diffusion_pytorch_model-00006-of-00006.safetensors",
          7595559224,
          "8b024bda8fb709ba69ec91f1efa5edc19e173d40dcb5b0936050c985167a1be9"
        ],
        "models_t5_umt5-xxl-enc-bf16.pth": [
          "models_t5_umt5-xxl-enc-bf16.pth",
          11361920418,
          "7cace0da2b446bbbbc57d031ab6cf163a3d59b366da94e5afe36745b746fd81d"
        ]
      }
    ]
  ],
  "wan14t": [
    [
      "Wan-AI/Wan2.1-T2V-14B",
      "a064a6c71f5be440641209c07bf2a5ce7a2ff5e4",
      {
        "Wan2.1_VAE.pth": [
          "Wan2.1_VAE.pth",
          507609880,
          "38071ab59bd94681c686fa51d75a1968f64e470262043be31f7a094e442fd981"
        ],
        "diffusion_pytorch_model-00001-of-00006.safetensors": [
          "diffusion_pytorch_model-00001-of-00006.safetensors",
          9887603256,
          "569d54a07279b89f8281421fccf27ee2459ea853ce6845d3536b8664b0070078"
        ],
        "diffusion_pytorch_model-00002-of-00006.safetensors": [
          "diffusion_pytorch_model-00002-of-00006.safetensors",
          9839059648,
          "b17ff172f262b4da91c31e8c46d3b7707f62cecfff6e18dd0072ab29eb350e46"
        ],
        "diffusion_pytorch_model-00003-of-00006.safetensors": [
          "diffusion_pytorch_model-00003-of-00006.safetensors",
          9839059744,
          "741fd1508cd0288f0bb0f4fb3df6734da521d5ff23746170c848564a367e2cea"
        ],
        "diffusion_pytorch_model-00004-of-00006.safetensors": [
          "diffusion_pytorch_model-00004-of-00006.safetensors",
          9839059744,
          "47b08ba289b127fc64979bc877ee07e1c87aeb8eb8cd47bcfd112682847981ba"
        ],
        "diffusion_pytorch_model-00005-of-00006.safetensors": [
          "diffusion_pytorch_model-00005-of-00006.safetensors",
          9839059744,
          "29e35f4cf0e3a61f4726c960f1babf71d65677a8c99fe704257d665c9498ee88"
        ],
        "diffusion_pytorch_model-00006-of-00006.safetensors": [
          "diffusion_pytorch_model-00006-of-00006.safetensors",
          7910235256,
          "91ac087a40b814331e87f5f015af11ba999275d48d2af49591b6bf7727d3c146"
        ],
        "models_t5_umt5-xxl-enc-bf16.pth": [
          "models_t5_umt5-xxl-enc-bf16.pth",
          11361920418,
          "7cace0da2b446bbbbc57d031ab6cf163a3d59b366da94e5afe36745b746fd81d"
        ]
      }
    ]
  ],
  "wan14i": [
    [
      "Wan-AI/Wan2.1-I2V-14B-720P",
      "8823af45fcc58a8aa999a54b04be9abc7d2aac98",
      {
        "Wan2.1_VAE.pth": [
          "Wan2.1_VAE.pth",
          507609880,
          "38071ab59bd94681c686fa51d75a1968f64e470262043be31f7a094e442fd981"
        ],
        "diffusion_pytorch_model-00001-of-00007.safetensors": [
          "diffusion_pytorch_model-00001-of-00007.safetensors",
          9847223624,
          "3c36c371b3060931770f693f22253a7de7c76fc79cffb0ab08032fb5a04784e4"
        ],
        "diffusion_pytorch_model-00002-of-00007.safetensors": [
          "diffusion_pytorch_model-00002-of-00007.safetensors",
          9797021016,
          "eb465c3d3ec91bf5562f8f9c1a7cbb010266012f255d05d0d5c8815524a1dd43"
        ],
        "diffusion_pytorch_model-00003-of-00007.safetensors": [
          "diffusion_pytorch_model-00003-of-00007.safetensors",
          9797041744,
          "072ebcc282f2d35c016c22fbc46e1c8eefa85745b9038ca4eea9e34cf4a47186"
        ],
        "diffusion_pytorch_model-00004-of-00007.safetensors": [
          "diffusion_pytorch_model-00004-of-00007.safetensors",
          9692142864,
          "3b3e8561340ad1d43e4569912810fdc24f83ddbcf4f2863c968114479113324b"
        ],
        "diffusion_pytorch_model-00005-of-00007.safetensors": [
          "diffusion_pytorch_model-00005-of-00007.safetensors",
          9692142864,
          "9700f2ba6194aad23a458adc6e73352ea982a0b1c7606f459cd3e559eacc270d"
        ],
        "diffusion_pytorch_model-00006-of-00007.safetensors": [
          "diffusion_pytorch_model-00006-of-00007.safetensors",
          9692142864,
          "148e81b477494ef9590acd8983f45116d4684919659ea2c0e747050458aa2346"
        ],
        "diffusion_pytorch_model-00007-of-00007.safetensors": [
          "diffusion_pytorch_model-00007-of-00007.safetensors",
          7061933536,
          "19f7ff97683bdbe3ee9ddada6f85d3e5d91a9b871a3beffdb5f19a1cc6208647"
        ],
        "models_clip_open-clip-xlm-roberta-large-vit-huge-14.pth": [
          "models_clip_open-clip-xlm-roberta-large-vit-huge-14.pth",
          4772359047,
          "628c9998b613391f193eb67ff68da9667d75f492911e4eb3decf23460a158c38"
        ],
        "models_t5_umt5-xxl-enc-bf16.pth": [
          "models_t5_umt5-xxl-enc-bf16.pth",
          11361920418,
          "7cace0da2b446bbbbc57d031ab6cf163a3d59b366da94e5afe36745b746fd81d"
        ]
      }
    ]
  ],
  "tokenizer": [
    [
      "Wan-AI/Wan2.1-T2V-1.3B",
      "37ec512624d61f7aa208f7ea8140a131f93afc9a",
      {
        "google/umt5-xxl/special_tokens_map.json": [
          "google/umt5-xxl/special_tokens_map.json",
          6623,
          "14855e7052ffbb595057dfd791d293c1c940db2c"
        ],
        "google/umt5-xxl/spiece.model": [
          "google/umt5-xxl/spiece.model",
          4548313,
          "e3909a67b780650b35cf529ac782ad2b6b26e6d1f849d3fbb6a872905f452458"
        ],
        "google/umt5-xxl/tokenizer_config.json": [
          "google/umt5-xxl/tokenizer_config.json",
          61728,
          "4e1cc1cd85599ce0b47fd0a746af188fe4043ff2"
        ]
      }
    ]
  ],
  "cog2": [
    [
      "zai-org/CogVideoX-2b",
      "1137dacfc2c9c012bed6a0793f4ecf2ca8e7ba01",
      {
        "model_index.json": [
          "model_index.json",
          411,
          "fb567b55facec3424156baa3ae3e1968cc4526b9"
        ],
        "scheduler/scheduler_config.json": [
          "scheduler/scheduler_config.json",
          482,
          "1cd0fa68fef783c8cdf693df52963325916c08e8"
        ],
        "text_encoder/config.json": [
          "text_encoder/config.json",
          783,
          "9bb422ed546933cdd114d6f86f08008317aa51ae"
        ],
        "text_encoder/model-00001-of-00002.safetensors": [
          "text_encoder/model-00001-of-00002.safetensors",
          4994582104,
          "4f2751ceeb2a96edd693e539dc5d6bba0b8d3814f49a9b3798403a0cec4b2e3d"
        ],
        "text_encoder/model-00002-of-00002.safetensors": [
          "text_encoder/model-00002-of-00002.safetensors",
          4530066248,
          "f63154532130422309532ff56f11945fbea8266c958e3133e8e5aef85c6293c7"
        ],
        "text_encoder/model.safetensors.index.json": [
          "text_encoder/model.safetensors.index.json",
          19885,
          "c8728bc3dca59d2616a2a594cbac3ddb9eb77d5b"
        ],
        "tokenizer/added_tokens.json": [
          "tokenizer/added_tokens.json",
          2593,
          "3f5132007c4fcf42b75b65c8b6aa49c7098bcdf4"
        ],
        "tokenizer/special_tokens_map.json": [
          "tokenizer/special_tokens_map.json",
          2543,
          "17ade346a1042cbe0c1436f5bedcbd85c099d582"
        ],
        "tokenizer/spiece.model": [
          "tokenizer/spiece.model",
          791656,
          "d60acb128cf7b7f2536e8f38a5b18a05535c9e14c7a355904270e15b0945ea86"
        ],
        "tokenizer/tokenizer_config.json": [
          "tokenizer/tokenizer_config.json",
          20617,
          "161715af5ee99558c9fcce7b31d3d547a72c349b"
        ],
        "transformer/config.json": [
          "transformer/config.json",
          758,
          "d60c8d31d51203a80c264afdf873c20f1cf2c0cb"
        ],
        "transformer/diffusion_pytorch_model.safetensors": [
          "transformer/diffusion_pytorch_model.safetensors",
          3387650264,
          "8fbb6a5e67c70885a8ed8e33df144ac61253e45977be5035fa18cfdf77d386c7"
        ],
        "vae/config.json": [
          "vae/config.json",
          879,
          "c402176986b75b2f31dd0837ea8a412f52a57eca"
        ],
        "vae/diffusion_pytorch_model.safetensors": [
          "vae/diffusion_pytorch_model.safetensors",
          862388596,
          "a410e48d988c8224cef392b68db0654485cfd41f345f4a3a81d3e6b765bb995e"
        ]
      }
    ]
  ],
  "cog5": [
    [
      "zai-org/CogVideoX-5b",
      "8fc5b281006c82b82d34fd2543d2f0ebb4e7e321",
      {
        "model_index.json": [
          "model_index.json",
          411,
          "4a41f43529aa4898eed1dcaea458b7200b06171f"
        ],
        "scheduler/scheduler_config.json": [
          "scheduler/scheduler_config.json",
          482,
          "806684e0f0ccd0fa4eeb90a5ba867fbe67b29877"
        ],
        "text_encoder/config.json": [
          "text_encoder/config.json",
          809,
          "d567cb594064ddfdf051542bbaf62a64bfcab02c"
        ],
        "text_encoder/model-00001-of-00002.safetensors": [
          "text_encoder/model-00001-of-00002.safetensors",
          4994582224,
          "9162b8ae9152e7a8e3bbebc535c8692783f50aec8cd3bb8ef6a751c432dd6392"
        ],
        "text_encoder/model-00002-of-00002.safetensors": [
          "text_encoder/model-00002-of-00002.safetensors",
          4530066360,
          "d3edef29693d52402b1cc7c362f031e052f2e9482ed0c765c6351950434349b0"
        ],
        "text_encoder/model.safetensors.index.json": [
          "text_encoder/model.safetensors.index.json",
          19885,
          "c8728bc3dca59d2616a2a594cbac3ddb9eb77d5b"
        ],
        "tokenizer/added_tokens.json": [
          "tokenizer/added_tokens.json",
          2593,
          "3f5132007c4fcf42b75b65c8b6aa49c7098bcdf4"
        ],
        "tokenizer/special_tokens_map.json": [
          "tokenizer/special_tokens_map.json",
          2543,
          "17ade346a1042cbe0c1436f5bedcbd85c099d582"
        ],
        "tokenizer/spiece.model": [
          "tokenizer/spiece.model",
          791656,
          "d60acb128cf7b7f2536e8f38a5b18a05535c9e14c7a355904270e15b0945ea86"
        ],
        "tokenizer/tokenizer_config.json": [
          "tokenizer/tokenizer_config.json",
          20617,
          "161715af5ee99558c9fcce7b31d3d547a72c349b"
        ],
        "transformer/config.json": [
          "transformer/config.json",
          757,
          "7298d569fb645c249614fa3763c56046e0a34e90"
        ],
        "transformer/diffusion_pytorch_model-00001-of-00002.safetensors": [
          "transformer/diffusion_pytorch_model-00001-of-00002.safetensors",
          9925342208,
          "b7101be7e75631130cdf4a63ad798452bdce29716aaa47829e882dd384c398bf"
        ],
        "transformer/diffusion_pytorch_model-00002-of-00002.safetensors": [
          "transformer/diffusion_pytorch_model-00002-of-00002.safetensors",
          1215340384,
          "ebe6c0e34a52c89f8ea8032a3a8a278a9ff1880dc70e1e6f3b840bcfd0396647"
        ],
        "transformer/diffusion_pytorch_model.safetensors.index.json": [
          "transformer/diffusion_pytorch_model.safetensors.index.json",
          103074,
          "d41c26fe26e4ab7adc941550d534ff27a17e7bea"
        ],
        "vae/config.json": [
          "vae/config.json",
          872,
          "8f2badea95227e1c8ce0df5c11920a930ae09829"
        ],
        "vae/diffusion_pytorch_model.safetensors": [
          "vae/diffusion_pytorch_model.safetensors",
          862388596,
          "a410e48d988c8224cef392b68db0654485cfd41f345f4a3a81d3e6b765bb995e"
        ]
      }
    ]
  ],
  "h3": [
    [
      "DiffSynth-Studio/MiniMax-H3-NF4",
      "363fdc8fbd7ae55f5b9e7fb87cf3d508df28ee0d",
      {
        "audio_vae_nf4.safetensors": [
          "audio_vae_nf4.safetensors",
          284004112,
          "759662130ba3618b7f196da8f983f857a1f1ec6af8110d657796d9792c0d64e5"
        ],
        "minimax-h3-fl2va-pruned-nf4.safetensors": [
          "minimax-h3-fl2va-pruned-nf4.safetensors",
          10483868433,
          "7c7b5080f6ee907a85cb44caa233ce121e8fa84de9dbac1e24d964c2232baea4"
        ],
        "minimax-h3-text-encoder-nf4.safetensors": [
          "minimax-h3-text-encoder-nf4.safetensors",
          15324775807,
          "0964f0634856e68522aa64b801afcd31b4e878619eff21a82324e2cd61690f13"
        ],
        "video_vae_nf4.safetensors": [
          "video_vae_nf4.safetensors",
          1613201536,
          "6d0cb4ff02ebb74cc6bca40018e6efae5082ccd7eb066fa1263098c6dbf8f6f1"
        ]
      }
    ],
    [
      "MiniMaxAI/MiniMax-H3",
      "12253298adb81e36757eabebb81d2ba1c0cc70cc",
      {
        "FL2VA/processor/chat_template.json": [
          "FL2VA/processor/chat_template.json",
          5499,
          "1081bacf1af7c7c6de4a585ce02cd0fd34e382da"
        ],
        "FL2VA/processor/merges.txt": [
          "FL2VA/processor/merges.txt",
          1671839,
          "20024bfe7c83998e9aeaf98a0cd6a2ce6306c2f0"
        ],
        "FL2VA/processor/preprocessor_config.json": [
          "FL2VA/processor/preprocessor_config.json",
          390,
          "2ea84a437d448ff71b08df68fdd949d5cc4ebb64"
        ],
        "FL2VA/processor/tokenizer.json": [
          "FL2VA/processor/tokenizer.json",
          7032403,
          "c6cc1014128b19d1fc46b1d30a23e3b1d35db421"
        ],
        "FL2VA/processor/tokenizer_config.json": [
          "FL2VA/processor/tokenizer_config.json",
          11003,
          "204d76f78dac6dedc820418c30bf01145de78a21"
        ],
        "FL2VA/processor/video_preprocessor_config.json": [
          "FL2VA/processor/video_preprocessor_config.json",
          385,
          "3ba673a5ad7d4d13f54155ecd38b2a94a6dac8fe"
        ],
        "FL2VA/processor/vocab.json": [
          "FL2VA/processor/vocab.json",
          2776833,
          "4783fe10ac3adce15ac8f358ef5462739852c569"
        ]
      }
    ]
  ],
  "hy": [
    [
      "tencent/HunyuanVideo",
      "6204ad6aea1a77ff5aba337c88278bb9500eb37d",
      {
        "transformers/mp_rank_00_model_states.pt": [
          "hunyuan-video-t2v-720p/transformers/mp_rank_00_model_states.pt",
          25642314002,
          "00f4be6dcdc12c9f9a0a412a1000a4ace857c384f2834e6a23b78e3e5d7cac6a"
        ],
        "vae/pytorch_model.pt": [
          "hunyuan-video-t2v-720p/vae/pytorch_model.pt",
          986000558,
          "95d1fc707c1421ccd88ea542838ab4c5d45a5babb48205bac9ce0985525f9818"
        ]
      }
    ],
    [
      "openai/clip-vit-large-patch14",
      "32bd64288804d66eefd0ccbe215aa642df71cc41",
      {
        "text_encoder/model.safetensors": [
          "model.safetensors",
          1710540580,
          "a2bf730a0c7debf160f7a6b50b3aaf3703e7e88ac73de7a314903141db026dcb"
        ]
      }
    ],
    [
      "DiffSynth-Studio/HunyuanVideo_MLLM_text_encoder",
      "8b06a772e1259b0b506f8b66c6043cf5a50636b0",
      {
        "text_encoder_2/config.json": [
          "config.json",
          688,
          "06edc6d4f1cf8e804c23c04c9dd079eaf00118b2"
        ],
        "text_encoder_2/model-00001-of-00004.safetensors": [
          "model-00001-of-00004.safetensors",
          4977222880,
          "2b02fba27be6e617a678a8e159275dc9084b1894c8627a9cb47a3d436f7f40d2"
        ],
        "text_encoder_2/model-00002-of-00004.safetensors": [
          "model-00002-of-00004.safetensors",
          4999802616,
          "ad5bc3adf916c67581a9d4868c160243de91b8630587165c7b072cce5d943c4f"
        ],
        "text_encoder_2/model-00003-of-00004.safetensors": [
          "model-00003-of-00004.safetensors",
          4915916080,
          "a1c6843f788cf3c5e8c10f612f7918d4a895986c43865263799950f942f2a9ee"
        ],
        "text_encoder_2/model-00004-of-00004.safetensors": [
          "model-00004-of-00004.safetensors",
          1168663096,
          "9aafa604e320220a6e89e487ee4bbbb154d39988a008264a522475e449a02e78"
        ],
        "text_encoder_2/model.safetensors.index.json": [
          "model.safetensors.index.json",
          23950,
          "e45bd8b44e7edfb71b47f5b12851f710035f2166"
        ]
      }
    ]
  ],
  "hyi": [
    [
      "tencent/HunyuanVideo-I2V",
      "3914f209367854b5e470f062c33159d5ab139e1e",
      {
        "transformers/mp_rank_00_model_states.pt": [
          "hunyuan-video-i2v-720p/transformers/mp_rank_00_model_states.pt",
          27907567620,
          "c9ffff60ca925633196fb7f2f549fbd038dc8c7ea1af5973052525af50ba773f"
        ],
        "vae/pytorch_model.pt": [
          "hunyuan-video-i2v-720p/vae/pytorch_model.pt",
          986000558,
          "95d1fc707c1421ccd88ea542838ab4c5d45a5babb48205bac9ce0985525f9818"
        ]
      }
    ],
    [
      "openai/clip-vit-large-patch14",
      "32bd64288804d66eefd0ccbe215aa642df71cc41",
      {
        "text_encoder/model.safetensors": [
          "model.safetensors",
          1710540580,
          "a2bf730a0c7debf160f7a6b50b3aaf3703e7e88ac73de7a314903141db026dcb"
        ]
      }
    ],
    [
      "xtuner/llava-llama-3-8b-v1_1-transformers",
      "b20fb3040caaf5d0b3751c0d86a94efdf5bb007d",
      {
        "text_encoder_2/config.json": [
          "config.json",
          1073,
          "d5c45ce4de7e5e4a7ceb0603c8730152f412f35a"
        ],
        "text_encoder_2/model-00001-of-00004.safetensors": [
          "model-00001-of-00004.safetensors",
          4997088760,
          "9bb04e272165e426273ce0524e139e2e0a67df322b337a21dc3cad757839bbd9"
        ],
        "text_encoder_2/model-00002-of-00004.safetensors": [
          "model-00002-of-00004.safetensors",
          4915917552,
          "268d2a5b0427bf992dd67e79fd1db200b6f95be61867bfe9345d370be2e6c68a"
        ],
        "text_encoder_2/model-00003-of-00004.safetensors": [
          "model-00003-of-00004.safetensors",
          4999820824,
          "3f8e9275cbb4ffa5607ce95502532aae71377284b251efe4c71f76883318f9ba"
        ],
        "text_encoder_2/model-00004-of-00004.safetensors": [
          "model-00004-of-00004.safetensors",
          1839769624,
          "8549ed634cc7b55fe3e1855855f6dfb369f496fcd7ddc5c21a5ed994e5a0dbe9"
        ],
        "text_encoder_2/model.safetensors.index.json": [
          "model.safetensors.index.json",
          70128,
          "54584d21690023aab789069877f431cc4fc8f741"
        ]
      }
    ]
  ],
  "ltxt": [
    [
      "Lightricks/LTX-2.5",
      "69ecadd4932572caf956135d41cbcdbd697aa442",
      {
        "diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors": [
          "diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors",
          42018190584,
          "31eb3cad89b9e54e99dd3baf286f70825ac4f6c660a70d9184d895be76d7bff4"
        ],
        "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors": [
          "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
          995778752,
          "eb5a71fe4068ee87ccdb1c3aa635e547ca76bd2d30ae20ae889f2c325c0677e8"
        ],
        "text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors": [
          "text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors",
          26263858182,
          "ef7243612fdae7a75cb4d5cee9433e81380675fb6c213bd98ae74a9cd16561d1"
        ],
        "vae/ltx-2.5-audio-vae-bf16.safetensors": [
          "vae/ltx-2.5-audio-vae-bf16.safetensors",
          364866540,
          "c52733d37f6a7fb7949c3dc0fb468c6cb2169e4d836983a73babb9f0d54837a5"
        ],
        "vae/ltx-2.5-video-vae-bf16.safetensors": [
          "vae/ltx-2.5-video-vae-bf16.safetensors",
          1472223346,
          "847e14ca7f3355debca0cea4eaa24ac0fbcdf0061da054ac89ca638a869ddba3"
        ]
      }
    ]
  ],
  "ltxi": [
    [
      "Lightricks/LTX-2.5",
      "69ecadd4932572caf956135d41cbcdbd697aa442",
      {
        "diffusion_models/ltx-2.5-22b-dev-transformer-bf16.safetensors": [
          "diffusion_models/ltx-2.5-22b-dev-transformer-bf16.safetensors",
          42018190584,
          "792a2bad501ca03262c0bc2ce7a2949e85b142ce18e30894aad5bc849c8e7584"
        ],
        "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors": [
          "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
          995778752,
          "eb5a71fe4068ee87ccdb1c3aa635e547ca76bd2d30ae20ae889f2c325c0677e8"
        ],
        "text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors": [
          "text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors",
          26263858182,
          "ef7243612fdae7a75cb4d5cee9433e81380675fb6c213bd98ae74a9cd16561d1"
        ],
        "vae/ltx-2.5-audio-vae-bf16.safetensors": [
          "vae/ltx-2.5-audio-vae-bf16.safetensors",
          364866540,
          "c52733d37f6a7fb7949c3dc0fb468c6cb2169e4d836983a73babb9f0d54837a5"
        ],
        "vae/ltx-2.5-video-vae-bf16.safetensors": [
          "vae/ltx-2.5-video-vae-bf16.safetensors",
          1472223346,
          "847e14ca7f3355debca0cea4eaa24ac0fbcdf0061da054ac89ca638a869ddba3"
        ]
      }
    ]
  ]
}
