"""
M5-a: Word 优先 + 文件夹名兜底解析测试
TDD Red 阶段。
"""
import os
import shutil
import tempfile
from unittest.mock import patch, MagicMock
from django.test import TestCase


class FolderNameParserTest(TestCase):
    """测试文件夹名兜底解析（无 Word 且 AI 失败时）"""

    def test_parse_year_and_title(self):
        """T4.5: 1933汉口市全图3 → year=1933, title=汉口市全图"""
        from map_api.services.metadata_resolver import parse_folder_name
        result = parse_folder_name("1933汉口市全图3")
        self.assertEqual(result['year'], 1933)
        self.assertEqual(result['title'], '汉口市全图')

    def test_parse_with_paren_source(self):
        """T4.5扩展: 1735武昌（法）1 → year=1735, title=武昌, source=法"""
        from map_api.services.metadata_resolver import parse_folder_name
        result = parse_folder_name("1735武昌（法）1")
        self.assertEqual(result['year'], 1735)
        self.assertEqual(result['title'], '武昌')
        self.assertEqual(result.get('source_note'), '法')

    def test_parse_long_title(self):
        """T4.5扩展: 1883湖北省城内外街道总图1 → 长标题正确解析"""
        from map_api.services.metadata_resolver import parse_folder_name
        result = parse_folder_name("1883湖北省城内外街道总图1")
        self.assertEqual(result['year'], 1883)
        self.assertEqual(result['title'], '湖北省城内外街道总图')

    def test_parse_no_year(self):
        """无年份前缀 → year=None, title=原文件夹名"""
        from map_api.services.metadata_resolver import parse_folder_name
        result = parse_folder_name("乾隆湖北巡抚陈辉祖奏修武昌城垣折附图")
        self.assertIsNone(result['year'])
        self.assertEqual(result['title'], '乾隆湖北巡抚陈辉祖奏修武昌城垣折附图')

    def test_parse_english_paren(self):
        """半角括号也能解析"""
        from map_api.services.metadata_resolver import parse_folder_name
        result = parse_folder_name("1735武昌(法)1")
        self.assertEqual(result['year'], 1735)
        self.assertEqual(result['title'], '武昌')
        self.assertEqual(result.get('source_note'), '法')


class WordPriorityTest(TestCase):
    """测试 Word 优先原则：有 .docx 时不调 AI 取标题"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="word_priority_")

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_docx(self, path, title, description):
        """生成真实的最小 docx（zip 结构）"""
        from docx import Document
        doc = Document()
        doc.add_paragraph(title)
        doc.add_paragraph(description)
        doc.save(path)

    def test_word_priority_ai_not_called_for_title(self):
        """T4.2: 有 .docx 时 AI 不被调用取标题，title 来自 Word"""
        from map_api.services.metadata_resolver import resolve_metadata
        folder = os.path.join(self.tmpdir, "1883湖北省城")
        os.makedirs(folder)
        docx_path = os.path.join(folder, "1883.docx")
        self._make_docx(docx_path, "1883湖北省城内外街道详图", "清代武昌街道图")

        # mock AI analyzer，若被调用则测试失败
        ai_mock = MagicMock()
        ai_mock.analyze_map_image.return_value = ({}, 0.0, "should not be called for title")

        result = resolve_metadata(
            folder_path=folder,
            image_path="/fake/image.jpg",
            ai_analyzer=ai_mock,
        )
        self.assertEqual(result['title'], "1883湖北省城内外街道详图")
        self.assertEqual(result['description'], "清代武昌街道图")
        self.assertTrue(result['source'], 'word')
        # AI 不应被调用于取标题
        ai_mock.analyze_map_image.assert_not_called()

    def test_ai_used_when_no_word(self):
        """无 .docx 时走 AI 识别"""
        from map_api.services.metadata_resolver import resolve_metadata
        folder = os.path.join(self.tmpdir, "no_docx_folder")
        os.makedirs(folder)

        ai_mock = MagicMock()
        ai_mock.analyze_map_image.return_value = (
            {'title': 'AI识别的标题', 'description': 'AI描述',
             'map_type': '城市图', 'historical_period': '清代'},
            0.85, None
        )

        result = resolve_metadata(
            folder_path=folder,
            image_path="/fake/image.jpg",
            ai_analyzer=ai_mock,
        )
        self.assertEqual(result['title'], 'AI识别的标题')
        self.assertEqual(result['source'], 'ai')
        ai_mock.analyze_map_image.assert_called_once()

    def test_folder_name_fallback_when_ai_fails(self):
        """T4.5: 无 Word + AI 失败 → 从文件夹名解析标题"""
        from map_api.services.metadata_resolver import resolve_metadata
        folder = os.path.join(self.tmpdir, "1933汉口市全图3")
        os.makedirs(folder)

        ai_mock = MagicMock()
        ai_mock.analyze_map_image.return_value = (None, None, "API timeout")

        result = resolve_metadata(
            folder_path=folder,
            image_path="/fake/image.jpg",
            ai_analyzer=ai_mock,
        )
        self.assertEqual(result['title'], '汉口市全图')
        self.assertEqual(result['year'], 1933)
        self.assertEqual(result['source'], 'folder_name')
