#include <algorithm>
#include <cstdint>
#include <expected>
#include <fcntl.h>
#include <filesystem>
#include <format>
#include <glaze/glaze.hpp>
#include <iostream>
#include <optional>
#include <string>
#include <string_view>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

    namespace fs = std::filesystem;

namespace {

// --- JSON-RPC 2.0 & MCP Data Models (Reflected automatically by Glaze) ---

struct ToolCallArgs {
  std::string symbol;
  bool prefix = false;
  size_t limit = 30;
};

struct RequestParams {
  std::optional<std::string> name;
  std::optional<ToolCallArgs> arguments;
};

struct RpcRequest {
  std::string jsonrpc = "2.0";
  std::optional<glz::raw_json> id;
  std::string method;
  std::optional<RequestParams> params;
};

struct TextContent {
  std::string type = "text";
  std::string text;
};

struct ToolCallResult {
  std::vector<TextContent> content;
  bool isError = false;
};

struct RpcError {
  int code;
  std::string message;
};

template <typename T> struct RpcResponse {
  std::string jsonrpc = "2.0";
  glz::raw_json id;
  T result;
};

struct RpcErrorResponse {
  std::string jsonrpc = "2.0";
  glz::raw_json id;
  RpcError error;
};

// --- RAII Memory-Mapped Tags File & O(log N) Binary Search ---

class MmapFile {
public:
  ~MmapFile() { close(); }
  MmapFile(const MmapFile &) = delete;
  MmapFile &operator=(const MmapFile &) = delete;
  MmapFile() = default;

  std::expected<std::string_view, std::string> open(const fs::path &path) {
    close();
    int fd = ::open(path.c_str(), O_RDONLY);
    if (fd < 0)
      return std::unexpected("Cannot open tags file");

    struct stat st {};
    if (::fstat(fd, &st) < 0 || st.st_size <= 0) {
      ::close(fd);
      return std::unexpected("Tags file is empty or unreadable");
    }

    size_ = static_cast<size_t>(st.st_size);
    data_ = ::mmap(nullptr, size_, PROT_READ, MAP_PRIVATE, fd, 0);
    ::close(fd);

    if (data_ == MAP_FAILED) {
      data_ = nullptr;
      size_ = 0;
      return std::unexpected("mmap failed");
    }
    return std::string_view(static_cast<const char *>(data_), size_);
  }

private:
  void close() {
    if (data_) {
      ::munmap(data_, size_);
      data_ = nullptr;
      size_ = 0;
    }
  }
  void *data_ = nullptr;
  size_t size_ = 0;
};

std::optional<fs::path> locate_tags_file() {
  fs::path cur = fs::current_path();
  while (true) {
    for (const char *rel : {".git/tags", ".tags", "tags"}) {
      fs::path candidate = cur / rel;
      std::error_code ec;
      if (fs::is_regular_file(candidate, ec))
        return candidate;
    }
    if (!cur.has_parent_path() || cur == cur.parent_path())
      break;
    cur = cur.parent_path();
  }
  return std::nullopt;
}

struct TagMatch {
  std::string_view symbol;
  std::string_view file;
  std::string_view line_num;
  std::string_view kind;
  std::string_view extra;
};

TagMatch parse_tag_line(std::string_view line) {
  TagMatch m{};
  size_t t1 = line.find('\t');
  if (t1 == std::string_view::npos)
    return m;
  m.symbol = line.substr(0, t1);

  size_t t2 = line.find('\t', t1 + 1);
  if (t2 == std::string_view::npos)
    return m;
  m.file = line.substr(t1 + 1, t2 - (t1 + 1));

  size_t ext = line.find(";\"\t", t2 + 1);
  if (ext == std::string_view::npos) {
    m.line_num = line.substr(t2 + 1);
    return m;
  }

  std::string_view excmd = line.substr(t2 + 1, ext - (t2 + 1));
  if (!excmd.empty() && excmd.front() >= '0' && excmd.front() <= '9') {
    m.line_num = excmd;
  }

  std::string_view fields = line.substr(ext + 3);
  size_t pos = 0;
  while (pos < fields.size()) {
    size_t next = fields.find('\t', pos);
    std::string_view tok = (next == std::string_view::npos)
                               ? fields.substr(pos)
                               : fields.substr(pos, next - pos);

    if (tok.starts_with("line:")) {
      m.line_num = tok.substr(5);
    } else if (tok.find(':') == std::string_view::npos && m.kind.empty()) {
      m.kind = tok;
    } else {
      m.extra = m.extra.empty() ? tok : fields.substr(pos);
    }
    if (next == std::string_view::npos)
      break;
    pos = next + 1;
  }
  return m;
}

std::vector<TagMatch> search_tags(std::string_view content,
                                  std::string_view query, bool prefix,
                                  size_t limit) {
  std::vector<TagMatch> results;
  if (content.empty() || query.empty())
    return results;

  size_t lo = 0, hi = content.size();
  while (lo < hi) {
    size_t mid = lo + (hi - lo) / 2;
    size_t line_start = (mid == 0) ? 0 : content.rfind('\n', mid - 1);
    line_start = (line_start == std::string_view::npos) ? 0 : line_start + 1;

    if (line_start >= content.size()) {
      hi = mid;
      continue;
    }
    size_t tab = content.find('\t', line_start);
    size_t nl = content.find('\n', line_start);
    std::string_view sym =
        content.substr(line_start, std::min(tab, nl) - line_start);

    if (sym < query) {
      lo = (nl == std::string_view::npos) ? content.size() : nl + 1;
    } else {
      hi = line_start;
    }
  }

  size_t pos = lo;
  while (pos < content.size() && results.size() < limit) {
    size_t nl = content.find('\n', pos);
    std::string_view line = (nl == std::string_view::npos)
                                ? content.substr(pos)
                                : content.substr(pos, nl - pos);

    if (!line.empty() && line.back() == '\r')
      line.remove_suffix(1);
    if (!line.empty() && !line.starts_with('!')) {
      size_t tab = line.find('\t');
      std::string_view sym =
          (tab == std::string_view::npos) ? line : line.substr(0, tab);

      bool matched = prefix ? sym.starts_with(query) : (sym == query);
      if (matched) {
        results.push_back(parse_tag_line(line));
      } else if (sym > query && !sym.starts_with(query)) {
        break;
      }
    }
    if (nl == std::string_view::npos)
      break;
    pos = nl + 1;
  }
  return results;
}

// --- MCP Tool Execution ---

ToolCallResult execute_tool(const RequestParams &params) {
  const std::string &tool_name = params.name.value_or("");

  if (tool_name == "rebuild_tags") {
    int rc = std::system(
        "if [ -d .git ]; then "
        "  git ls-files -co --exclude-standard | ctags -L - --extras=+rq "
        "--fields=+n --c++-kinds=+p -f .git/tags 2>/dev/null; "
        "else "
        "  ctags -R --extras=+rq --fields=+n --c++-kinds=+p --exclude=.git "
        "--exclude=build --exclude=node_modules -f .tags . 2>/dev/null; "
        "fi");
    if (rc == 0) {
      return {.content = {{.text = "Tags index rebuilt successfully."}}};
    }
    return {.content = {{.text = "Failed to run ctags (ensure universal-ctags "
                                 "is installed)."}},
            .isError = true};
  }

  if (tool_name == "find_symbol") {
    const auto &args = params.arguments.value_or(ToolCallArgs{});
    if (args.symbol.empty()) {
      return {.content = {{.text = "Error: 'symbol' parameter is required."}},
              .isError = true};
    }

    size_t limit = std::clamp<size_t>(args.limit, 1, 100);
    auto tags_path = locate_tags_file();
    if (!tags_path) {
      return {.content = {{.text = "No tags file found (.git/tags, .tags, or "
                                   "tags). Call rebuild_tags first."}},
              .isError = true};
    }

    MmapFile mmap_file;
    auto content = mmap_file.open(*tags_path);
    if (!content) {
      return {.content = {{.text = std::format("Error reading {}: {}",
                                               tags_path->string(),
                                               content.error())}},
              .isError = true};
    }

    auto matches = search_tags(*content, args.symbol, args.prefix, limit);
    if (matches.empty()) {
      return {.content = {{.text = std::format(
                               "No matches found for '{}' in {}.", args.symbol,
                               tags_path->filename().string())}}};
    }

    std::string out = std::format("Found {} match(es) in {}:\n", matches.size(),
                                  tags_path->string());
    for (const auto &m : matches) {
      out += std::format("- {} | {}:{}", m.symbol, m.file,
                         m.line_num.empty() ? "?" : m.line_num);
      if (!m.kind.empty())
        out += std::format(" [{}]", m.kind);
      if (!m.extra.empty())
        out += std::format(" ({})", m.extra);
      out.push_back('\n');
    }
    return {.content = {{.text = std::move(out)}}};
  }

  return {.content = {{.text = std::format("Unknown tool: {}", tool_name)}},
          .isError = true};
}

template <typename T> void send_json(const T &payload, std::string &out_buf) {
  out_buf.clear();
  if (auto ec = glz::write_json(payload, out_buf); !ec) {
    std::cout << out_buf << '\n' << std::flush;
  }
}

} // namespace

int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);

  // Pre-parsed static JSON responses for handshake & tool discovery
  constexpr std::string_view kInitResult =
      R"({"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"ctags-mcp","version":"1.0.0"}})";

  constexpr std::string_view kToolsListResult =
      R"json({"tools":[)json"
      R"json({"name":"find_symbol","description":"Fast O(log N) Universal Ctags lookup for symbol definitions, prototypes, and references.",)json"
      R"json("inputSchema":{"type":"object","properties":{)json"
      R"json("symbol":{"type":"string","description":"Exact symbol name or prefix (e.g. 'MyClass' or 'ns::func')"},)json"
      R"json("prefix":{"type":"boolean","description":"Match symbols starting with 'symbol' (default: false)"},)json"
      R"json("limit":{"type":"integer","description":"Max results to return (1-100, default: 30)"})json"
      R"json(},"required":["symbol"]}},)json"
      R"json({"name":"rebuild_tags","description":"Regenerate the Universal Ctags index (.git/tags or .tags) for the current repository.",)json"
      R"json("inputSchema":{"type":"object","properties":{}}})json"
      R"json(]})json";
std::string line;
std::string out_buf;
out_buf.reserve(4096);
while (std::getline(std::cin, line)) {
  if (line.empty())
    continue;
  RpcRequest req;
  // error_on_unknown_keys = false ignores extra MCP client fields cleanly
  auto ec = glz::read<glz::opts{.error_on_unknown_keys = false}>(req, line);
  if (ec || !req.id)
    continue; // Ignore malformed lines or notifications without an id
  if (req.method == "initialize") {
    send_json(RpcResponse<glz::raw_json>{.id = *req.id,
                                        .result = glz::raw_json{kInitResult}},
               out_buf);
  } else if (req.method == "ping") {
    send_json(
        RpcResponse<glz::raw_json>{.id = *req.id, .result = glz::raw_json{"{}"}},
        out_buf);
  } else if (req.method == "tools/list") {
    send_json(
        RpcResponse<glz::raw_json>{.id = *req.id,
                                 .result = glz::raw_json{kToolsListResult}},
        out_buf);
  } else if (req.method == "tools/call") {
    auto result = execute_tool(req.params.value_or(RequestParams{}));
    send_json(RpcResponse{.id = *req.id, .result = std::move(result)},
               out_buf);
  } else {
    send_json(RpcErrorResponse{.id = *req.id,
                                .error = {.code = -32601,
                                          .message = "Method not found"}},
               out_buf);
  }
}
return 0;
}
