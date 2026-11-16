"""Exact reviewed curation requests; no model grammar or run authorization.

Pairs were recomputed from unchanged T032 PR #103 bytes at
commit ae125f442c780bf46dbb0e5f789cab655dfdbfa5, independently reviewed in
https://github.com/florinbrunner/python-test-anchoring/pull/103#issuecomment-6714409632.
The inert test archive preserves those bytes. Changing either side requires review
and a new image source snapshot; registry enrollment alone grants no admission.
"""

from __future__ import annotations

import ast

from .permitted import GRAMMAR_VERSION, SuiteAdmission, _admit_suite, _Grammar, _require, admit_suite
from .preparation import ExecutionRequest, prepare

CURATION_GRAMMAR_VERSION = "restricted-curation-int-v1"
CURATION_TYPE_REPORT_KIND = "restricted_pytest_curation_int_v1"

# Finite reviewed (implementation, public function, suite digests). No file discovery.
AUTHORIZATIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "4705bfce24cea5cfd0c76d4fae469ddd85f574228d608c73691adb0e245cfacd",
        "difference",
        (
            "4e4b874d0f2678974c7a8e5341c8467ab39527b39350b3b9326b280745dfc197",
            "0e4e47aeb1c06a2cf4b8a1a3bd412f6631cf0d196960c517da2c8681dacb6d58",
            "0aefdc675c55002a20dae921a77a4ab8c08b8e8ed208b1e2ace7849a0c21aae6",
            "4fd56f549d39824d8313d509a4a3d62d790edf384b5fdc3f68ea393a4fcc366e",
            "86500d5cf675a1334154db4b1d480e121db8151f95153b12a27358c78a8499a3",
            "dc033248619baf669a4a345dd9e7922037d2d76d3d647b96b02c3ea0695fbdc3",
            "a4d280488322e3940a58ee966e94a8c6b8ed404e4fb375ea5a56454a22bbd746",
            "aa8858329e01fe3b5c8700e7b63ab56c1da032418c6dd36c38141b3afe48f995",
            "cceb83205da06e2e37babbc316f72e3bd56147d8962a6475ad811849669468ae",
            "a357415b8ce7052863d6ddc77540d583b167013773539fcf406477247c100325",
            "96604b039daa2019a50fe06dd5728ae89cd413f4292ac99abd95033f7242a810",
            "e7f2427062a60edb87f3ed279a052c3f1eb75c9234d50aab1b86faea927170ec",
        ),
    ),
    (
        "bf348c640fbbef54d97623b98c00ffe866ddfc742f28b1c364953ec35dda8584",
        "next_smallest_palindrome",
        (
            "57fc422176cbeab6b82dad69dae2db87a8300ee9e5fe1bf7f8e44180c370fd7a",
            "2f620039b314128949f3476700f8ce6287f7437cc920ba788a286d33ef3bfa58",
            "04ef48ef6ab955790096f930de07eba4e0bd5f2534e1fdd6f802c498fa367709",
            "df844cbb512089c7add8ab1806d80dbfe832b097dfbdf08c234cd2225ff78e83",
            "fc8675316dcb06a63476665c891c59f77ec4c289b6492278367bb75e8dcd8549",
            "65030e2cb0eb169e11bda12d8cee03ceb5a7d545e7384045e34577da529ba28f",
            "a3f9023c891e2e0a91d68990d46b2caea5851efcd8d264e5d7fd5ba51f4cb79e",
            "87d138f6140cc6d88dc06aa3b9bf490e4216b4e716035bb89b0601cf727e4379",
            "4a4d3d245cb1d2d9af000bbb2066074d88c0f81d1c85c4bc760f44a8a0be7e6a",
            "9e2e9c046c8c02dc4101af631fbb492ce3efff95516012ce52c5fd4e2c5b980e",
            "9d3849255b93b86aeb0981c796db7c90b5a168ba277d72fd5d4990e02871aff3",
            "7a20dd54e33f5828052f75d5f695e7d7518b4c318d0aab381dfd277b7d3f9359",
        ),
    ),
)


# T035 inert preparation pairs; scientific/build/execution approval remains pending.
BATCH02_GRAMMAR_VERSION = "restricted-curation-types-batch02-v1"
BATCH02_REPORT_KIND = "restricted_pytest_curation_types_batch02_v1"
BATCH02_TYPES = frozenset({"int", "bool", "tuple", "str", "list", "float"})
BATCH02_AUTHORIZATIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "186c7488301550217261a31b57abc0691764660f6e691c9b595c541368fcce24",
        "and_tuples",
        (
            "d0e37fe74a8af50439524fed9e2ada719539116f5ca3efbc29450ea6af384709",
            "ea534fce05d2961715e7fd1aa60eaad8069ff9746eab2e831c8468d7acf12322",
            "5aeb45e748a8b4401c0071ea8f208e92ddbc66444dcb2e5c605e04fd6e91bc52",
            "71455181fb05491fcb3765a1aa281a00847ccfb29117770b669bb4cec8614e88",
            "33cde9f410040ba48099798e85edd7d1740266753fa48a26fd84ef63e8e0c9f8",
            "c3f6b0af33ae1cf64da42d5fdff9bef87336df5ce3baeb3c7c9ff23b76f7f022",
            "be0cdfe75f3ca9b80f9d606c4ce547eb1dcad6ea6697d7450874d2b74dfc6786",
            "d50e67968c046f0cbed66e426402a0aba30b817e3d3a54457e2a284e6b92e3a9",
            "9699cb575581ff12491cf90f224a5267319652496d47e362d5f3ae9530977adb",
            "b12003360d49690be6496285c878c6803d653019b123fb3df8a840e0249431da",
            "130f9f6717134901b98c5ffd0cc1cb731d9f2dceef72116471471199921a55a6",
            "50a0f258c6c2ce19091bb1dd70e60b7bedf3bf0350d4055e81448c7e115e2a3c",
            "f695ce98315b661420fcdc02483e839db975e4d3eecaba4fb6aeab1a34a3fa5a",
        ),
    ),
    (
        "d68de8a6eafb6d6ceef0b094f881a24431cb73f76dee096b80f1fb0a23d2c679",
        "find_Max_Num",
        (
            "89eb40fbf5496c360c3765fe38843e57bb9ae83a763c10618139ce1e1ffe0c55",
            "9e52f2ce783ec5821698021bdbfbaccc59018c09f4a472853d671107dc9f3a2f",
            "15f38704f5fb45b3fe6a305882c7aced1ed7d10496b89cf677640155cc146e2d",
            "33acbb1bec682afd537b667f6116e678b05e57482a85de2d27619a41547ff849",
            "604b56d58dad97e360b8a6767eaa0e9739703914f6645dc065a261d017be5074",
            "89b5267d4981d4ce63f96cd01e1eb1101ca3a1cc2ddc85b5577e4e6cdf1ce250",
            "6c863765877a716646c35a7d8a34dedfaa51dace548df08e1bcb92cb3af7ddaf",
            "2a1252b76132a32e02ac00f1750fb1edc810fe5d0b1c6d1bd9578e894f1d7cf3",
            "c106628afef202154ae42bd41885c5d3e02b2b1a88bcc4fb0e1e840ea138dec5",
            "7264cab5a1e9a647d2202017a44bfc71446518e292abdca23da0783d45b41a0f",
            "806d0056422ce87e4126bdc9e5fd8a6c2ecdb39cebed30b0632c983038102052",
            "776c640ca26eb1c8a5f4ac3ca9250ff99b990aa468c42e6964d84b391c0757e6",
        ),
    ),
    (
        "94fe16712aed1f8cdf6bf68b41402750fe1ac5d48776b213686734239ffe331d",
        "odd_values_string",
        (
            "d5f2f64375a5e4e15e5be333de0e51a6518156bc58569ae49ae7bda2152c8597",
            "2425199bd5c5c87c4434e112dcd22f2dea46879d7585f800853ed4bc67f01670",
            "6697843603bcf8ff457ac48c2da55b64291e6265e3f740c0732107ae84b6fd4e",
            "df89719514e545f628234b017780ad3387845c6aaa4ced8e14afc611807b843d",
            "53f371fe22130715248951863a2bf401e31866b173a486ec06c76dbb154bade1",
            "b1fac0af9f79fb0dfae0b29f6506d8e51fafa259ec898372de2ce1c3245920b4",
            "f48fb3b2996d31a30baec78d0ce38818ce0990049a6f676636a1f8e4da0de982",
            "91309e6331044fe964a614fc7e23e365f49183a68a6cf88305b74b32724649f2",
            "63d5b974f989399146e46e610a82d5540ecb3744f40f7734e81a09e6fc2029c3",
            "0d02657c2af62d78dabc5bbaf6b73fe2082150e0daf74a133a9515d7f5faca7d",
            "afa1dfc45ec60d2e7b244123181db64ce4362b2cfb55fc681fef852d8a6aeef1",
            "3c9c7d8c677b0fd6f3b9383bd086b676a229f8c912e1a509450c31f261047ac0",
        ),
    ),
    (
        "71ed75158c6f48bb01eea229894651ce00b70d62d64bc22e63af7f12839cbae7",
        "large_product",
        (
            "70801bf77721438589c1f491d617d3f0ddfd9dd0f053187bf0cdf072f4cbf43c",
            "1eea788546c1fc0f24bb57cc054ac3c1cc0b22c0fbee22a6ced4bbbb14367a86",
            "fef3dfb42b4a08a1e37b34342e86d0eead8e7176e81c426d0e7a448ad449d04d",
            "ff5d56287a50cb194a65ff77a4a2e6cb66aaa469d3a51704c7f147535b8053c4",
            "1ecb3f79057d8cc17859487f5700b083b322d9a9c528c017e27a44be4e4cf6da",
            "961886f515263bb4ecb5d268fdbd889b7f604d69706536cf262e138c0eb050a6",
            "b015dd25491e0de8351a6cead7be177824d72c13fea33fda8b3a18fbbf92da3e",
            "e44bbd5306a7d78bf68eee1058a96c5364d9f60c4f9c75b9bd0cff35efd65b75",
            "cf99df329a364b03d3738a6a39f1cd86cb2b2bb58966a52d23409a80520b3654",
            "c68013fe445f11c4cb2e8e76dd050d51f563c2b97fa8f16b55c07240304fcdcd",
            "4bcbb82ad2537557628a104d8409f0d35e7e129cdd79c97f29b07892cc47d558",
            "ee36c72059c7b666aff6a7980b5c5c4b41cd358b36d92adf8757c5223d35baed",
        ),
    ),
)


# T037 preparation only; enrollment, build, execution and human review remain pending.
BATCH03_GRAMMAR_VERSION = "restricted-curation-types-batch03-v1"
BATCH03_REPORT_KIND = "restricted_pytest_curation_types_batch03_v1"
BATCH03_AUTHORIZATIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "694501b134f23c6d7ed8fae21a1805529a3d20cb45438ce5f7f7baed96efcfda",
        "Split",
        (
            "5893ce314984e0dfa78294cca0ab05076a098e561e64dea3a02c271becadb606",
            "a24275fd3af0942dae7038e7e4da54bcf67897ffb3b12cfb3e563bebfcc80819",
            "047cdf9e0cf12514a626d01b5b05f658ebd95dd92bfa08bb8dcd242d6d8ac90c",
            "9969bf7d8afe0d0cde222f610919fc960589645a6b08b384a5c964e297f4a634",
            "a36d7ea34f4f3aed98bf8e7668fdc4b582fbf45fc07a55df7a5314d9dee834e1",
            "a955e854e76fc3e60fa1188e6dc33268e0b0014271929d8090ed3803e77ead0c",
            "0e73427f323ddb61f8c70ad26fd9573e84d7be6460995d1164523c4d9aa91b4f",
            "3d510bd24a466e227212927e5aae50b29a6c47fa1c7d9933e9ad045dac9b40b3",
            "8cd5c1676c6320cd5d0ea53b92f6ec3babcc410ed8ff7a8bf8ac859078069037",
            "2e54b5dad6db163e1a1912a7f0962688a11d9954651a1b7d7ef6b7835bb36164",
            "d4c09196592be3db0e03603b0528ec16089037993502405aadc231957e8d38ea",
            "da088a2b07fbfa247eea88ebb40345669659da71f03186e69d9011a81a0229f2",
        ),
    ),
    (
        "abc34b6c4975d4c5bd2350cd2c269dd5766f895885475e6e37a3821564157f19",
        "remove_Occ",
        (
            "1b596723c61eb93d7d53cc6d7267c40e369059867980acd0622623f6f4b39abe",
            "92a1da327c896608220e3a9391defaf05b6773da21c0c6e786c49bc6d9f28a2c",
            "8d66ce892d7bca36e051b7e89d978183677bd12492726e240fcab84f646d7a61",
            "445e9cec3ae0fd871bc1ad54f9b8395233012f0f27d19eee86c8ac9024dfca25",
            "77743c510f91d4947004170755fb970ac5f17eb61d0ad2a62feed9ddccafd431",
            "62526f651676b0344baf96635b5cf440c7246ed94804c79c09aee4268fbd895a",
            "7b39b664bdd4aa441f54cf25f1ffba3d5047d7694b65c359a33cfa91618854bc",
            "d708dfe12cdde416634ea860d24f825df44ac0eb42428a32611d5b8ae34de9e9",
            "7df5dbc03ea71c30a7621b4782caafbcd1e23bcbbd54d7f8eb9eee3169c73b7f",
            "dff4c4ff76710a8ba13652bd5db7e181f43c2476bb2f815ae836027fa7356343",
            "b46a5e04797fb34ae459dc821401c45feb363b427dd71e06e98915b726bb54be",
            "d142b64193127d48e5523e616a7b7bcbdd304d511341580e156f7757e872af0d",
        ),
    ),
)


# T055 exact immutable T054 pairs; separate engineering activation is required.
BATCH04_GRAMMAR_VERSION = "restricted-curation-types-batch04-v1"
BATCH04_REPORT_KIND = "restricted_pytest_curation_types_batch04_v1"
BATCH04_AUTHORIZATIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "26056144584a4bed8996178644940c17c7bc10d3a51fc665b837da1401608bd6",
        "bell_Number",
        (
            "70026df97cf065ab7349bb89e3e5792666a233120cb4576ae58dc5fa40130cc0",
            "6f51a9823eff3820a5c6f0fba16de2e8c22df5a2fd3b01c8b136899e3303ee96",
            "a419b1a4c67a9171ffda7059005ec047de0293540c9d3d9fc7510e2ac4f6d14d",
            "820edbe6ec87c6f8630434a63ad69ee771d475ffdc332737eb77305e062a5496",
            "77942787bd58a5e8f159736fb6b2a1473a61db2eef233c2132b79beaf4dc9d42",
            "8aa68d0739221b26afd7a63c14ced106c2869549572c945a8722f53a873e98fb",
            "fb23b5b5fd21cc3991fa6ee56b67705abaaf490ef911538d855c957ea761f73a",
            "e1d6719a8c271bfccfd86f4841fa3dea225121f6938d8d0b68b85343f4e6733a",
            "ca17446c107d0e3ddc203e98fff40aaeacd2802359fad69a2da4922a246909fd",
            "5c84b07a95232417cd7310a0522223386e8915133735531841d8a2fe4b513e0e",
            "1c810a5cad45e17d5a99baa94d66c036ae7e709b85dc61b407a2b49a4eabf3b9",
            "4f3b7d04102b8ba229bae8181f309869d7aacf880925de0651505b04ca2d4d02",
        ),
    ),
    (
        "130d3c90823b6267fae36f8a9042bc77900ce3a30bf8d2f5cb26b7a9731c33e8",
        "sub_list",
        (
            "65206d4b8b3c6f063100464c383e6af9e54827d00a0939e681c9b226a890feca",
            "fef2dbbb10fcfc9b8cf756216b5db221b96b9e6ffe620d8847c848639bbb5dbf",
            "a4e65adc0e7f1b017b1c55a143f263921f93fe2987c0d85bcd170cc7ce93212e",
            "97d1f5e6c2b57d9ab57e44989cdf70378878bc172dd9121ccfbce0838c8bd9a8",
            "60cf3cbd46a3ca10a0e7012e21d50af7d569d9486f99e8beeaef1a586b1a54b9",
            "47ab0e1d065ec40dd31ff26657bd57adad5bbe83fe9cc1deecbc6376752e70ee",
            "99baffd7b56b2684b5e65ca9ce4944bbb8d173efce278e6cf10022d9eb99b25c",
            "c0a042d06091990214b46439ba8a1f8a17faa9e8cff7c67c4dc942d90c529a89",
            "58c3832605ebec7d2def8c3fc8623964f7a5e1e4cee82694f2df905018b822f5",
            "8c531064f68085a91f4148f7225b2f79f737d4d2ae36d83538bbbafffc5a6a8e",
            "9ebed522cbd6e09b18a775cb28f026fac9e3bd383dd2fe37c31807f0010471a9",
            "48650bd2f83c436254b64dfbe40e7ebe98ce3bee2e23e7b059b43b926ccf13e5",
        ),
    ),
    (
        "1f44f681bbc1ee3569a67c411b00a689ef94736eba4536e7df1a9f66ccb0b6bb",
        "find_lucas",
        (
            "e6c921e6a15b3d40e15f8185d023f017cf1d2c44506f2f2d24e922e835d4a1c9",
            "6ec56b74540c3541ec388bb95f8d81841fd984511b38286b695134e37b21e502",
            "dc17fc198623e051a24cb69e37aca738236d2bf66f300db78ae055ba98ab2389",
            "08a4e2c9f0a940b9f68827726991fef87ac671f4b9067662dc7cea87ce90fb0e",
            "65663cff8ea39a1260b57b7859315a84bc94709e79f11294d21b5e61efd688a2",
            "a1eaab3c0ef1645487d2d07783e44bb9ab02fa1e6a423c34f6a28c8e80ea09eb",
            "4f9d5b678407722d68175dc575965842f86dde1b70d067393e766b5ad9a2275a",
            "33f866e419e8119d0e474ce7f09cf4d7c55b5ec63627e2ad7ec180fd491ece2d",
            "669a45749458abd00d730111d890b73d74e69e2cee583bf3d08fd136c8cf10b1",
            "5132151fa7091daff8e7e343e4919a7abc7943886e0c0a2392778035e0f48912",
            "dc38c57830724a8161b05adb2babc3182858a82c630e06191a013c36ee84aeac",
            "d683921850effe4dc42d35045f969dafe9604a8b994eadc5988ef19a88fa6406",
            "2786c4a1e9034824740d03033bd3281e07fb435b3854591837754692504c188a",
            "20bee7abc6c968ed76dc081498050a50ad541789b251a85271bf8a64ea7b439f",
            "5c49a7dbcf9189a762e80940ec2226fad566d7cd749515f8afa309e1438225cc",
            "41a24ac892ec522b5e9292599e36da5d19d51d5473145a069343056400edc682",
            "a855552c2d87b52b34dd97b719d274adaa7860d9f4774dde439c355074c515b0",
            "ea6aec9b1870513d7e1e69dae4123edc5979dc7b8cfac3eb97ec0f4d476fd9ab",
            "aef9ba7769b05f9168fe9ae5b47eb427029d349444ae70162f60deaa0322d06e",
            "d94d72cd8d09537a921855df1f80385ab382dec96938ca13ce01c18ecf446934",
            "12b31ce8097053e89be1d93c1fdc3e4e28a695afa697b26f97370b6a84dbe7fb",
            "0fac6ba2531dad49e7b9ca01e630135a89bf81958e651679e279cf2fa7018071",
            "f85f0fa9c90c943c59809bd89c752d6fae68162fba1eb18c1427f645e4c4ef35",
            "9b2e70f973074d53d184753508a77f25b5d2105f43c12e00db291ccfdf581bc0",
            "66751db8fa5bf414b6a4167ed213459693bf5b80ac0a7f6facefd74b1f4baa59",
            "f33fe739baeefaf78fcfe959ff364bada4cfdb6466c91f2fa18caabf7f80cd00",
            "bc6adf53293c141fbafd02d27cfbde195a6ce00330fbbef3542d56081e4040ef",
            "18a9368ee31d27bed81c888ce7a0ba9669fca0c89a1143b93760b3b14a4b7a86",
            "2e27be158c981429fe16da7fee05f5b9955a2dc0b79dd8b705af78624203165c",
            "e13d9c962cda87caf294e15662c3c5af60cd6aff576fc75ebd2578765441f74c",
            "c56edc940c1db4e244c9d97547488b1d7c7d78af0ff724c237231a218b1f29cf",
            "642ce0c7b40565c25229abb2c405207178e3bf9e06a0cec32385026aca6d88a1",
            "1146e09e8170fa96f8f2e6551b84357342ecac610080a3ed9a34c62ff86b5118",
            "fe8a5a127f5884da6b70f528260f4a924ac4ba6003584fb94b032ec596655ddf",
            "742fe90d586fc86146651ae75ed74b7b6fab1578fff48522da454f3d1ac1bc4c",
            "a64e50d2d08e8dbad938cadc584049049a30ffab1a937a4c0ce9bd843076579c",
            "d1f7f47cbcac2f17d3fa08b51a6f9cf77861875eee2d2ec28cc99d234019106f",
            "b22f1aa98d3560dc694d1d7f3c443bfb0355be43c3b8111ddbd90bd1153d4093",
            "c85fb435db22e56d9710fd86f1928486371603e0eea2dcbc885552cc15c76fed",
            "444fd3e1f8d3d5b610f8d8cc66a3589d5b73a08b59c2b0e683d295cca0a7f3a2",
            "330344e18a21265eaff5ee81bc0532bb874d1c8c99870f0a8648535edf55d39f",
            "057f2cf5ef6cb91eb4b4daf5bfdeca13ba7dbcefbc3253c082e9162107426114",
            "c225f434a003334585b862bac8ac8c83e67c9bac9e7c6b455f5f8830801bd5bc",
            "d49573d49c1d34e40adbd5628cb006ad8926bb288534522a9f9c721f13f56516",
            "244d7e3ad01684ad3a27a6b5cf5cd96a04857ae823f7171d7ef75698045b8357",
            "9e61a4fa1d547ace50c701411a47a290ee48dac9c0c2f71a41728329c46f434d",
        ),
    ),
    (
        "84289ea4b828a5ab9c8390eef82e47848e48827dfbb3358ea8397e8b03a9137c",
        "get_total_number_of_sequences",
        (
            "b608812388bd8444e1abc6dcfe0228d212613f668b0a01e22633a91d51245439",
            "bc453263d68ddb1ca427ab2e31511cd9d15d1c38e9cb99cb9298aa1f1bd1e874",
            "4af7967480046ee3dc21fdb9b940f8becce96d83e22cbd4b479111609c48cb96",
            "404769cf0ea3fd1500c302b4e52ba1ff64d596dca1aa7eae8fdd3bd0be6728df",
            "9c4d5231ca500146618d798e354e9b6c6f577dbd4ed3fed0ecb4628a448d54a0",
            "0a932500db8dee876884ed5dc5bb494210bc03eb9f4bc048ac5c4816f4a699f8",
            "e6859d62f19658317b6db55a4a003696a370be881076fbe7787641faf8534cb8",
            "ec624b8930d6f6fc83c5e4c05197d9271b78b0b6f2fbda1dcbd63adda7c51ebc",
            "4b1ec16b4377ab4aac92feca228222181e6159f3104be049d18e855369e1830f",
            "fc25548152a6a93a309087ce45d11e823db927c63e61a322323fae4c059aa211",
            "31ad0361e46f5d5f6b3045d9b57a3696aa1d946da72a89958a920de8408bfe2b",
            "606442ee3657b3636c5e94d9f951ddc8ca931c410912f537bb04f04b9b9558bd",
        ),
    ),
    (
        "1301235530eae80eaabfd0e0e5d69b480074f361b333cb7e3611469ec29b11ec",
        "sum_in_range",
        (
            "e7c7f0eff1257da98447f7ed8ff9313e61c849448aa3b1ff905c8435bfff5e47",
            "1a1a60452953e16bfd9415ea2962c82a0ac4c6fa1b6fbc85bc50b8efcdd4fe1b",
            "39b480564ce573a30525a5bd7b0d4da0bf251bbaf6caf9634e202d3e3cc8b81d",
            "f57404ffa56bd77a06d7036505cd5e6b1003344d611be642385921bdac36c2a1",
            "b772939f7056e78c7ef88cb8780ea2b7a9e626eb11233a3529510bb7e646b83a",
            "4f55cfa1e6729cbd006e4df3786e91a25fa7d35184623d48f31902b6b6e7d189",
            "24383574400f61997633efa664046ef3cae55972d97a967df74f8797a77407fc",
            "a3aabb000c0f51349d6ec2c023f35f059a487be898f2b902cd2c56b192040993",
            "8a2f52dd0fb13425c65716582dd826e6147435b34745af5ca7d04a326d64f6c5",
            "4ac33b9118dffbbcc7c7433501ec7d53716bbeb8d26996c76e75c6afad923fae",
            "22208fcc14c68ab753d62637836402906b3ec9baabad6aea7a81c064488f4762",
            "5621636ab587bf99cda88dad8a37e95beb73a864ccc41be114d301d2d6ee1885",
        ),
    ),
    (
        "b5e612272fb3b46e504a18534fa061621c1531da0ad508166770a3ee4640234e",
        "replace_specialchar",
        (
            "1e2de69edc4a966d7f677a8b429471568e2a38e3ae745ed3680cbf53c74b43cc",
            "8fdef2515a174f3d14dbe22ccfd95369b4b4300b24d0ea0cd7df688191fa775f",
            "f879a13f7bec41887e23bfc8d589670a2f22e0ba4ddf197f97231feac9b0e982",
            "b3baaef846b9c22ae66ad4cdb5e5c7cd00401f14ed5d09770555f4e1cd91edde",
            "11f75332fe9a11adc1054131fdc771db132c8052e009a4f767427d96ed839f5d",
            "dbf0f589952f2cf9d9e5774780503bb09203fa884cefbbf1cb33f47669942736",
            "bdf2a1bc5607b62cdc6734764b3a31d8ba90c266d0909cade520be809b23cc3a",
            "28af5cb919b1ac234a191dfe7f768ac14861bef9b7a28ba3a9d0ae8cb842e47e",
            "afcbd1c73dfcd22e53cd1a4108604d6a716bfd5a0e79c17bc44cdc9ea894e92f",
            "e43d6bff42f088c85e020e15ddc8163a29c4861880ac778c96c90b69177affdf",
            "19ffa5fac802789492da83518bc1b511183637e8f7f5eff265cf3af6221061fb",
            "d8ad5e93c4593cc9c49ddb045ef00b25334542d61adadb22072d701ebec02c3b",
            "64c4aaced032cbbe273ac651f987a4796307c77d7d3a4b476795cdcd1a489495",
        ),
    ),
    (
        "261c43ead79fdc3130b51a9a415b741783d350c405ed6dda6f7585ee5429fe3d",
        "check_element",
        (
            "bbc4f24e873baa1e1d9ad38baa6977cbbb1529f24662b653706fafedb69f22d3",
            "b184f7735bdb884079a6744805bd9e8477af3c42b7db4c40040a91db664d7172",
            "59bab763a1169e8a946ed0b4e6387eabdcfbd0056c68804e5787c76714a494ff",
            "81ab8138e942eb3af2095f395df7fc8d7240b296328e684828bab5802f35f129",
            "0ab1ae559f249fd87afc0358a92f0a7b753334c53f953a41d58ebfd726ac80dc",
            "d3c375cf1bdd2c09fd941467cd6014cddcd138fbe45be002e8295f7c3dd5b181",
            "3bee8910d7fdebb7b585435b45805d11d0137558360dfe51cca441fe4899e3dc",
            "92d6b679e6b6ebde96c05f1fbc3049a4863a4268cb7b29655c39a64de6369c9e",
            "04880b61651410f0841d260ca37ab6693a6aaa966772fa8731bb687d34860101",
            "0b4f95ac01542c39d8e567f0a96eeb46a428b880f77b3103f1dfcc002c8c7d46",
            "005e75188e20176d46f243c1e59f6fd78462b8224513eebd3e6ca50b5d41348e",
            "8652664cc37e8abded93a150462d38d66617971a7abf35ad4691fabe0b079d0f",
        ),
    ),
    (
        "552d81d05fa2b738139d7184622bd04126d7d90ca3b714eb828e6ba70df25475",
        "check_min_heap",
        (
            "e090c175962019e8c414d9518ee21249734a8c5701e97decdafe6fd86e22d336",
            "51132ea57b89afeec92533e0e7fc67e7a937abb0aac063f0d0e3511f6c6c1dd1",
            "77c7c8ec0b969db26bb08f028f48af55b0c45556585ee9e144260bc3c6d2af3a",
            "9663c849f8745cd48e6542af31e2aa8e1d82d3950974cf9c0e23b2ac7deb50e9",
            "74268ba879ba7fe8ab6009952b88bcbf30ae6eb14d5e1f93c29c214d5aaed622",
            "5b7244ab0a5d2238d65577ae44b59b796754decbd7e02ce338a5b2829e61fd2f",
            "5f8988d46efae691bf77aeff0465a05941a73ffca2c8d676b516398238be1883",
            "0eb3a6f899a4277d3bc936f3690fae8aba449cf33b12ab99224d2ea69c0699e9",
            "88c59f7d5d3141a4abde88049f69dea80ac0025de0ed7bd3c1651c0e18b62be2",
            "4c9512dada552a7e11c648e596b66cf5ca80d65e314f0549dcdd89cda23cc34d",
            "53bc08f79ac71277abc6bef412085e80abd265a8385e48369fafdb7b7771ab7b",
            "d0ae076489ddefbae4122443192b5d05783f02af864f62350a8f127d8249e69f",
        ),
    ),
    (
        "77b56b1ebfef2ce92d822d0f34015b8e0ecd02ba9fa6f221ba55c3cc52b09c91",
        "first_odd",
        (
            "d4d3a6d4f74797bb6052144d39af5a6e29fbc67c31f08e9d1586bd4b8040fda3",
            "3de748aa2ece9fbbfd994566d954547f8cb9ae40bd3c0d37aaf1b3a8fba4934b",
            "a056d7c047add10e6defac70b6352bddda77abf35f388a51df29b608e6e1f23f",
            "590b5c424c2370e161689ea3709b66c9ceed348f8f486ef8c7455f038682deef",
            "534a9f5354b647ac92c816a0a2ecf52e4b7582765f585c03252b46141250ba13",
            "01ca05af8629dce40fdd43f37512f9c24dd8de82af817d4b1f3830f8eb43e80e",
            "c8706c7595fc9c596a83aef5e5f4700b8f106b5fc38146c5703ae0cd03a771f5",
            "6c57b67e69851d42cf1ccc976f445e906880e4596c48815026518ee0d3e6e8e6",
            "68ccd85b9662ccaccabc0d5120e3f4b4b133da4d5da0963c535dc6af7fcb8187",
            "8721ab013e23c70ccf6ab8f13836d1d568aa49e198a1a20a098eb3c59bca9970",
            "94d109abc869b6f56e746527c8f5fc59e96c783a5dfce32c36a1ba2d22cccfd8",
            "7d021f985ffa015272c362786174d4c233fc05f98e07b786a27b2439838d48d3",
        ),
    ),
)


def batch04_public(suite_sha256: str, implementation_sha256: str) -> tuple[str, ...] | None:
    """Select only the fixed 143 suite/reference pairs and exact public interface."""
    for implementation, function, suites in BATCH04_AUTHORIZATIONS:
        if implementation_sha256 == implementation and suite_sha256 in suites:
            return (function,)
    return None


def batch03_public(suite_sha256: str, implementation_sha256: str) -> tuple[str, ...] | None:
    """Exact inert batch03 pairs, using only the existing fixed assertion syntax."""
    for implementation, function, suites in BATCH03_AUTHORIZATIONS:
        if implementation_sha256 == implementation and suite_sha256 in suites:
            return (function,)
    return None


def batch02_public(suite_sha256: str, implementation_sha256: str) -> tuple[str, ...] | None:
    """Finite exact pairs only; neither discovery nor a caller-selected mode."""
    for implementation, function, suites in BATCH02_AUTHORIZATIONS:
        if implementation_sha256 == implementation and suite_sha256 in suites:
            return (function,)
    return None


def curation_public(suite_sha256: str, implementation_sha256: str) -> tuple[str, ...] | None:
    """Select only an exact reviewed byte pair, never a label or caller flag."""
    for implementation, function, suites in AUTHORIZATIONS:
        if implementation_sha256 == implementation and suite_sha256 in suites:
            return (function,)
    return None


def request_grammar(request: ExecutionRequest) -> str:
    prepared = prepare(request)
    if curation_public(prepared.suite_sha256, prepared.implementation_sha256) is not None:
        return CURATION_GRAMMAR_VERSION
    if batch02_public(prepared.suite_sha256, prepared.implementation_sha256) is not None:
        return BATCH02_GRAMMAR_VERSION
    if batch03_public(prepared.suite_sha256, prepared.implementation_sha256) is not None:
        return BATCH03_GRAMMAR_VERSION
    if batch04_public(prepared.suite_sha256, prepared.implementation_sha256) is not None:
        return BATCH04_GRAMMAR_VERSION
    return GRAMMAR_VERSION


def curation_report_kind(grammar_version: str, ordinary: str) -> str:
    """Keep finite curation routes distinct from each other and ordinary reports."""
    if grammar_version == CURATION_GRAMMAR_VERSION:
        return CURATION_TYPE_REPORT_KIND
    if grammar_version == BATCH02_GRAMMAR_VERSION:
        return BATCH02_REPORT_KIND
    if grammar_version == BATCH03_GRAMMAR_VERSION:
        return BATCH03_REPORT_KIND
    if grammar_version == BATCH04_GRAMMAR_VERSION:
        return BATCH04_REPORT_KIND
    _require(grammar_version == GRAMMAR_VERSION, "unknown report grammar")
    return ordinary


class _CurationGrammar(_Grammar):
    def __init__(self, public: tuple[str, ...], tests: set[str], pytest_imported: bool) -> None:
        super().__init__(public, tests, pytest_imported)
        _require(not set(public) & {"type", "int"}, "reserved curation interface")
        self.reserved |= {"type", "int"}

    def assert_statement(self, node: ast.Assert, bound: set[str]) -> None:
        expression = node.test
        if (
            isinstance(expression, ast.Compare)
            and len(expression.ops) == 1
            and isinstance(expression.ops[0], ast.Is)
            and len(expression.comparators) == 1
            and isinstance(expression.comparators[0], ast.Name)
            and expression.comparators[0].id == "int"
            and isinstance(expression.left, ast.Call)
            and isinstance(expression.left.func, ast.Name)
            and expression.left.func.id == "type"
        ):
            call = expression.left
            _require(
                node.msg is None
                and len(call.args) == 1
                and not call.keywords
                and isinstance(call.args[0], ast.Name)
                and call.args[0].id in bound,
                "type assertion requires one bound local and no message",
            )
            return
        super().assert_statement(node, bound)


class _Batch02Grammar(_Grammar):
    def __init__(self, public: tuple[str, ...], tests: set[str], pytest_imported: bool) -> None:
        super().__init__(public, tests, pytest_imported)
        reserved = BATCH02_TYPES | {"type"}
        _require(not set(public) & reserved, "reserved curation interface")
        self.reserved |= reserved

    def assert_statement(self, node: ast.Assert, bound: set[str]) -> None:
        expression = node.test
        if (
            isinstance(expression, ast.Compare)
            and len(expression.ops) == 1
            and isinstance(expression.ops[0], ast.Is)
            and len(expression.comparators) == 1
            and isinstance(expression.comparators[0], ast.Name)
            and expression.comparators[0].id in BATCH02_TYPES
            and isinstance(expression.left, ast.Call)
            and isinstance(expression.left.func, ast.Name)
            and expression.left.func.id == "type"
        ):
            call = expression.left
            _require(
                node.msg is None
                and len(call.args) == 1
                and not call.keywords
                and isinstance(call.args[0], ast.Name)
                and call.args[0].id in bound,
                "type assertion requires one bound local and no message",
            )
            return
        super().assert_statement(node, bound)


def admit_request_suite(request: ExecutionRequest, public_functions: tuple[str, ...]) -> SuiteAdmission:
    """Parse only; the registry, image and outer isolation remain separate requirements."""
    prepared = prepare(request)
    public = curation_public(prepared.suite_sha256, prepared.implementation_sha256)
    if public is not None:
        _require(public_functions == public, "curation public interface mismatch")
        return _admit_suite(request.suite, public_functions, _CurationGrammar, CURATION_GRAMMAR_VERSION)
    public = batch02_public(prepared.suite_sha256, prepared.implementation_sha256)
    if public is not None:
        _require(public_functions == public, "curation public interface mismatch")
        return _admit_suite(request.suite, public_functions, _Batch02Grammar, BATCH02_GRAMMAR_VERSION)
    public = batch03_public(prepared.suite_sha256, prepared.implementation_sha256)
    if public is not None:
        _require(public_functions == public, "curation public interface mismatch")
        return _admit_suite(request.suite, public_functions, _Batch02Grammar, BATCH03_GRAMMAR_VERSION)
    public = batch04_public(prepared.suite_sha256, prepared.implementation_sha256)
    if public is not None:
        _require(public_functions == public, "curation public interface mismatch")
        return _admit_suite(request.suite, public_functions, _Batch04Grammar, BATCH04_GRAMMAR_VERSION)
    return admit_suite(request.suite, public_functions)


class _Batch04Grammar(_Batch02Grammar):
    """Standalone exact types and guarded fixed-path float.hex only, no reflection."""

    def __init__(self, public: tuple[str, ...], tests: set[str], pytest_imported: bool) -> None:
        super().__init__(public, tests, pytest_imported)
        self.checked: dict[tuple[str | int, ...], str] = {}

    def test(self, node: ast.FunctionDef) -> int:
        self.checked.clear()
        return super().test(node)

    def fixed_path(self, node: ast.expr, bound: set[str]) -> tuple[str | int, ...]:
        if isinstance(node, ast.Name):
            _require(node.id in bound, "type/hex requires bound local")
            return (node.id,)
        _require(
            isinstance(node, ast.Subscript)
            and isinstance(node.slice, ast.Constant)
            and type(node.slice.value) is int
            and node.slice.value >= 0,
            "type/hex requires fixed nonnegative literal subscript path",
        )
        assert isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
        assert type(node.slice.value) is int
        return (*self.fixed_path(node.value, bound), node.slice.value)

    def body(self, statements: list[ast.stmt], bound: set[str], *, docstring: bool = False) -> None:
        # No conditional guard propagation; these exact suites use straight-line statements.
        for statement in statements:
            _require(
                isinstance(statement, (ast.Assign, ast.Assert)), "batch04 requires straight-line assertions"
            )
            if isinstance(statement, ast.Assign):
                for target in statement.targets:
                    if isinstance(target, ast.Name):
                        self.checked = {
                            path: kind for path, kind in self.checked.items() if path[0] != target.id
                        }
            super().body([statement], bound)

    def assert_statement(self, node: ast.Assert, bound: set[str]) -> None:
        import re

        expression = node.test
        if isinstance(expression, ast.Compare) and len(expression.ops) == len(expression.comparators) == 1:
            left, right = expression.left, expression.comparators[0]
            if isinstance(left, ast.Call) and isinstance(left.func, ast.Name) and left.func.id == "type":
                _require(
                    node.msg is None
                    and isinstance(expression.ops[0], ast.Is)
                    and isinstance(right, ast.Name)
                    and right.id in BATCH02_TYPES
                    and len(left.args) == 1
                    and not left.keywords,
                    "standalone exact builtin type assertion required",
                )
                assert isinstance(right, ast.Name)
                self.checked[self.fixed_path(left.args[0], bound)] = right.id
                return
            if isinstance(left, ast.Call) and isinstance(left.func, ast.Attribute):
                _require(
                    node.msg is None
                    and isinstance(expression.ops[0], ast.Eq)
                    and left.func.attr == "hex"
                    and not left.args
                    and not left.keywords
                    and isinstance(right, ast.Constant)
                    and type(right.value) is str
                    and re.fullmatch(r"-?0x[0-9a-f]+\.[0-9a-f]+p[+-][0-9]+", right.value) is not None,
                    "only no-argument float.hex equality to a fixed hexadecimal string",
                )
                _require(
                    self.checked.get(self.fixed_path(left.func.value, bound)) == "float",
                    "float.hex requires prior exact float type assertion on the same path",
                )
                return
        super().assert_statement(node, bound)
