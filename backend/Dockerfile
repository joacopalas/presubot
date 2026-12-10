# Cargo.lock resolvió dependencias con MSRV 1.88 (varios crates usan
# edition 2024). Con 1.82 el build falla al parsear sus manifiestos.
FROM rust:1.88-bookworm AS builder

WORKDIR /build

# Primero solo manifiestos + main.rs vacío para cachear deps
COPY Cargo.toml Cargo.lock ./
RUN mkdir -p src && echo 'fn main() {}' > src/main.rs
RUN cargo build --release
RUN rm -rf src

# Ahora copiamos el código real y reconstruimos
COPY src ./src
RUN touch src/main.rs  # invalidar caché del dummy
RUN cargo build --release

FROM debian:bookworm-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /build/target/release/presubot-backend /usr/local/bin/presubot-backend

EXPOSE 3001

CMD ["presubot-backend"]