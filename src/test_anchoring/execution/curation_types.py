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
    return GRAMMAR_VERSION


def curation_report_kind(grammar_version: str, ordinary: str) -> str:
    """Keep finite curation routes distinct from each other and ordinary reports."""
    if grammar_version == CURATION_GRAMMAR_VERSION:
        return CURATION_TYPE_REPORT_KIND
    if grammar_version == BATCH02_GRAMMAR_VERSION:
        return BATCH02_REPORT_KIND
    if grammar_version == BATCH03_GRAMMAR_VERSION:
        return BATCH03_REPORT_KIND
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
    return admit_suite(request.suite, public_functions)
