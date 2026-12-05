"""스트림 리더 단위 테스트.

실행: 프로젝트 폴더에서  python -m unittest discover -s tests -v
"""
import inspect
import os
import tempfile
import unittest

from streaming_algos.stream import Event, read_amazon_ratings, read_movielens_ratings


class StreamReaderTest(unittest.TestCase):
    def write_temp_file(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8", newline="")
        handle.write(text)
        handle.close()
        self.addCleanup(os.remove, handle.name)
        return handle.name

    def test_amazon_format(self):
        path = self.write_temp_file("B001,A1,5.0,1000\nB002,A2,4.0,1001\n")
        self.assertEqual(
            list(read_amazon_ratings(path)),
            [Event("A1", "B001", "5.0", "1000"), Event("A2", "B002", "4.0", "1001")],
        )

    def test_movielens_format(self):
        path = self.write_temp_file("1::1193::5::978300760\n2::661::3::978302109\n")
        self.assertEqual(
            list(read_movielens_ratings(path)),
            [Event("1", "1193", "5", "978300760"), Event("2", "661", "3", "978302109")],
        )

    def test_windows_line_endings(self):
        path = self.write_temp_file("B001,A1,5.0,1000\r\nB002,A2,4.0,1001\r\n")
        self.assertEqual([event.timestamp for event in read_amazon_ratings(path)], ["1000", "1001"])

    def test_reader_is_lazy_and_limit_stops_early(self):
        path = self.write_temp_file("".join(f"B{number},A{number},5.0,{number}\n" for number in range(100)))
        reader = read_amazon_ratings(path, limit=10)
        self.assertTrue(inspect.isgenerator(reader))  # 호출만으로는 파일을 읽지 않는다
        self.assertEqual(len(list(reader)), 10)


if __name__ == "__main__":
    unittest.main()
