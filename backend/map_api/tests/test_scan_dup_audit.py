"""
M1-T1: scan_dup_audit MD5 计算与已知重复对检测
TDD Red 阶段：先写失败测试，定义 DupAuditor 服务接口。
"""
import hashlib
import os
import shutil
import tempfile
from django.test import TestCase


class DupAuditorMD5Test(TestCase):
    """测试 MD5 计算正确性"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="dup_audit_test_")

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_md5_correctness(self):
        """T1.1: MD5 计算与 hashlib 一致"""
        from map_api.services.dup_auditor import DupAuditor

        content = b"hello world map content"
        path = os.path.join(self.tmpdir, "test.jpg")
        with open(path, "wb") as f:
            f.write(content)

        expected = hashlib.md5(content).hexdigest()
        auditor = DupAuditor()
        actual = auditor.compute_md5(path)
        self.assertEqual(actual, expected)

    def test_md5_large_file_streaming(self):
        """T1.1扩展: 大文件分块流式 MD5，结果与一次性计算一致"""
        from map_api.services.dup_auditor import DupAuditor

        # 写 5MB 内容（模拟大 TIF 的分块读取）
        content = b"x" * (5 * 1024 * 1024)
        path = os.path.join(self.tmpdir, "large.tif")
        with open(path, "wb") as f:
            f.write(content)

        expected = hashlib.md5(content).hexdigest()
        auditor = DupAuditor()
        actual = auditor.compute_md5(path, chunk_size=1024 * 1024)
        self.assertEqual(actual, expected)


class KnownDuplicatePairTest(TestCase):
    """测试已知重复对检测：编年序列 vs 顶层副本"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="dup_audit_pair_")
        # 模拟目录结构
        # tmpdir/
        #   01武汉历史地图编年序列2024.7.29/1933汉口市全图3/IMG_0001.JPG  (content X)
        #   1933汉口市全图3/IMG_0001.JPG                                  (content X, 副本)
        #   胡晋鄂发来图片/unique.jpg                                      (content Y, 独有)
        self.chrono_dir = os.path.join(self.tmpdir, "01武汉历史地图编年序列2024.7.29")
        self.top_dup_dir = os.path.join(self.tmpdir, "1933汉口市全图3")
        self.unique_dir = os.path.join(self.tmpdir, "胡晋鄂发来图片")

        for d in [self.chrono_dir, self.top_dup_dir, self.unique_dir]:
            os.makedirs(d)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_known_duplicate_pair_detected(self):
        """T1.2: 编年序列与顶层同内容文件，canonical 应在编年序列"""
        from map_api.services.dup_auditor import DupAuditor

        dup_content = b"identical map content for 1933"
        unique_content = "unique map from 胡晋鄂".encode("utf-8")

        # 编年序列副本（应为 canonical，P0 优先级）
        os.makedirs(os.path.join(self.chrono_dir, "1933汉口市全图3"), exist_ok=True)
        with open(os.path.join(self.chrono_dir, "1933汉口市全图3", "IMG_0001.JPG"), "wb") as f:
            f.write(dup_content)
        # 顶层副本（应为 duplicate，P2）
        with open(os.path.join(self.top_dup_dir, "IMG_0001.JPG"), "wb") as f:
            f.write(dup_content)
        # 独有文件
        with open(os.path.join(self.unique_dir, "unique.jpg"), "wb") as f:
            f.write(unique_content)

        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)

        # 验证：去重后 canonical 数 = 2（dup_content + unique_content）
        self.assertEqual(len(result["canonical"]), 2)

        # 验证：1 个重复
        self.assertEqual(len(result["duplicates"]), 1)

        # 验证：canonical 路径在编年序列（P0 优先）
        dup_md5 = hashlib.md5(dup_content).hexdigest()
        canonical_for_dup = next(
            c for c in result["canonical"] if c["md5"] == dup_md5
        )
        self.assertIn("01武汉历史地图编年序列", canonical_for_dup["path"])

        # 验证：重复项指向顶层副本
        duplicate_entry = result["duplicates"][0]
        self.assertIn("1933汉口市全图3", duplicate_entry["path"])
        self.assertNotIn("01武汉历史地图编年序列", duplicate_entry["path"])

    def test_path_priority_chronology_first(self):
        """T1.2扩展: 显式验证路径优先级 P0(编年序列) > P1(顶层独有) > P2(顶层重复)"""
        from map_api.services.dup_auditor import DupAuditor

        content = b"priority test content"
        md5 = hashlib.md5(content).hexdigest()

        # 三处出现同一内容
        for path in [
            os.path.join(self.chrono_dir, "mapA", "img.jpg"),
            os.path.join(self.top_dup_dir, "img.jpg"),
            os.path.join(self.unique_dir, "img.jpg"),
        ]:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(content)

        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)

        canonical = next(c for c in result["canonical"] if c["md5"] == md5)
        # canonical 必须在编年序列
        self.assertIn("01武汉历史地图编年序列", canonical["path"])

        # 其余两个是重复
        dups = [d for d in result["duplicates"] if d["md5"] == md5]
        self.assertEqual(len(dups), 2)


class TileFolderDetectionTest(TestCase):
    """测试 A 类切片文件夹识别"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="tile_detect_")
        from PIL import Image as PILImage
        self.PILImage = PILImage

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_tile_image(self, path, color='red', idx=0):
        """生成一张真实的小尺寸 JPG，每张内容不同（模拟真实切片照片）"""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        img = self.PILImage.new('RGB', (800, 600), color=color)
        # 加 idx 像素差异，确保每张 MD5 不同（真实切片照片内容各不相同）
        img.putpixel((10, 10), (idx % 256, (idx * 2) % 256, (idx * 3) % 256))
        img.save(path, 'JPEG')

    def test_tile_folder_detected_img_pattern(self):
        """T1.5a: IMG_\\d+ 模式 164 张同尺寸 → 识别为切片文件夹"""
        from map_api.services.dup_auditor import DupAuditor
        folder = os.path.join(self.tmpdir, "1933汉口市全图3")
        for i in range(164):
            self._make_tile_image(
                os.path.join(folder, f"IMG_{8181 + i}.JPG"),
                color='red', idx=i
            )
        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        tile_folders = result["tile_folders"]
        self.assertEqual(len(tile_folders), 1)
        self.assertEqual(tile_folders[0]["image_count"], 164)
        self.assertIn("1933汉口市全图3", tile_folders[0]["folder_path"])

    def test_tile_folder_detected_cm1u_pattern(self):
        """T1.5b: CM1U\\d+ 模式 328 张同尺寸 → 识别为切片文件夹"""
        from map_api.services.dup_auditor import DupAuditor
        folder = os.path.join(self.tmpdir, "1925江汉堤防志")
        for i in range(328):
            self._make_tile_image(
                os.path.join(folder, f"CM1U{9528 + i}.JPG"),
                color='blue', idx=i
            )
        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        self.assertEqual(len(result["tile_folders"]), 1)
        self.assertEqual(result["tile_folders"][0]["image_count"], 328)

    def test_non_tile_folder_not_detected(self):
        """T1.5c: 3 张不同尺寸图片 → 不是切片文件夹"""
        from map_api.services.dup_auditor import DupAuditor
        folder = os.path.join(self.tmpdir, "single_map")
        sizes = [(800, 600), (400, 300), (1200, 900)]
        os.makedirs(folder, exist_ok=True)
        for i, sz in enumerate(sizes):
            img = self.PILImage.new('RGB', sz, color='green')
            img.save(os.path.join(folder, f"map_{i}.jpg"), 'JPEG')
        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        self.assertEqual(len(result["tile_folders"]), 0)

    def test_tile_folder_below_threshold_not_detected(self):
        """T1.5d: 7 张同尺寸（< 8 阈值）→ 不是切片文件夹"""
        from map_api.services.dup_auditor import DupAuditor
        folder = os.path.join(self.tmpdir, "small_set")
        for i in range(7):
            self._make_tile_image(
                os.path.join(folder, f"IMG_{i}.JPG"),
                color='red'
            )
        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        self.assertEqual(len(result["tile_folders"]), 0)

    def test_tile_folder_non_sequential_names_not_detected(self):
        """T1.5e: 20 张同尺寸但文件名随机（无连续编号）→ 不是切片"""
        from map_api.services.dup_auditor import DupAuditor
        folder = os.path.join(self.tmpdir, "random_names")
        random_names = ["武汉.jpg", "武昌.jpg", "汉口.jpg", "汉阳.jpg", "黄陂.jpg",
                        "新洲.jpg", "葛店.jpg", "磨山.jpg", "沙口.jpg", "祁家湾.jpg",
                        "木兰.jpg", "东湖.jpg", "南湖.jpg", "硚口.jpg", "江岸.jpg",
                        "江汉.jpg", "硚口2.jpg", "青山.jpg", "洪山.jpg", "东西湖.jpg"]
        for name in random_names:
            self._make_tile_image(os.path.join(folder, name), color='red')
        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        self.assertEqual(len(result["tile_folders"]), 0)


class AuditCSVOutputTest(TestCase):
    """测试审计 CSV 输出与大 TIF 处理"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="audit_csv_")
        self.logs_dir = tempfile.mkdtemp(prefix="audit_logs_")
        from PIL import Image as PILImage
        self.PILImage = PILImage

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.logs_dir, ignore_errors=True)

    def test_csv_output_format(self):
        """T1.6a: 审计输出 4 份 CSV + summary.json，格式正确"""
        from map_api.services.dup_auditor import DupAuditor
        # 1 个唯一文件 + 1 个重复
        content = b"map content A"
        os.makedirs(os.path.join(self.tmpdir, "folderA"))
        with open(os.path.join(self.tmpdir, "folderA", "a.jpg"), "wb") as f:
            f.write(content)
        os.makedirs(os.path.join(self.tmpdir, "folderB"))
        with open(os.path.join(self.tmpdir, "folderB", "a_copy.jpg"), "wb") as f:
            f.write(content)

        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        csv_paths = auditor.write_csv_reports(result, self.logs_dir)

        # 4 份 CSV + 1 份 JSON
        for name in ["canonical.csv", "duplicates.csv", "tile_folders.csv"]:
            self.assertTrue(os.path.exists(csv_paths[name]))
        self.assertTrue(os.path.exists(csv_paths["summary"]))

        # canonical.csv 含表头 + 1 行
        import csv
        with open(csv_paths["canonical.csv"], encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1)
        self.assertIn("path", rows[0])
        self.assertIn("md5", rows[0])

        # duplicates.csv 含表头 + 1 行
        with open(csv_paths["duplicates.csv"], encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1)
        self.assertIn("canonical_path", rows[0])

        # summary.json 可解析
        import json
        with open(csv_paths["summary"], encoding="utf-8") as f:
            summary = json.load(f)
        self.assertEqual(summary["total_files"], 2)
        self.assertEqual(summary["canonical_count"], 1)
        self.assertEqual(summary["duplicate_count"], 1)

    def test_large_tif_no_crash(self):
        """T1.6b: 大 TIF 不崩（模拟，用小 TIF 但走相同代码路径）"""
        from map_api.services.dup_auditor import DupAuditor
        # 生成一张 TIF（用小尺寸，但走 TIF 读取路径）
        tif_path = os.path.join(self.tmpdir, "big_map.tif")
        img = self.PILImage.new('RGB', (1000, 800), color='brown')
        img.save(tif_path, 'TIFF')

        auditor = DupAuditor()
        md5 = auditor.compute_md5(tif_path)
        self.assertEqual(len(md5), 32)

        # 尺寸读取不崩
        dims = auditor._get_image_dimensions(tif_path)
        self.assertEqual(dims, (1000, 800))

    def test_empty_folder_skipped(self):
        """T1.7a: 空文件夹不崩，不出现在结果中"""
        from map_api.services.dup_auditor import DupAuditor
        os.makedirs(os.path.join(self.tmpdir, "empty_folder"))  # 空文件夹
        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        self.assertEqual(result["summary"]["total_files"], 0)
        self.assertEqual(len(result["canonical"]), 0)

    def test_non_image_files_ignored(self):
        """T1.7b: 非图片文件被忽略"""
        from map_api.services.dup_auditor import DupAuditor
        os.makedirs(os.path.join(self.tmpdir, "mixed"))
        with open(os.path.join(self.tmpdir, "mixed", "notes.txt"), "w") as f:
            f.write("not an image")
        with open(os.path.join(self.tmpdir, "mixed", "readme.md"), "w") as f:
            f.write("# readme")
        # Word 文档也应被忽略
        with open(os.path.join(self.tmpdir, "mixed", "meta.docx"), "wb") as f:
            f.write(b"fake docx")
        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        self.assertEqual(result["summary"]["total_files"], 0)

    def test_hidden_files_skipped(self):
        """T1.7c: 隐藏文件、macOS 元数据文件被忽略"""
        from map_api.services.dup_auditor import DupAuditor
        os.makedirs(os.path.join(self.tmpdir, "folder"))
        for name in [".hidden.jpg", "._IMG_0001.JPG", "~$temp.docx"]:
            with open(os.path.join(self.tmpdir, "folder", name), "wb") as f:
                f.write(b"hidden")
        auditor = DupAuditor()
        result = auditor.audit(self.tmpdir)
        self.assertEqual(result["summary"]["total_files"], 0)
