# Chronicle

Chronicle is a headless, config-driven calendar sync service focused on syncing calendars and smart scheduling.
It's configured primarily through a YAML file (see `chronicle.example.yaml`) — the REST API is there for
day-to-day operations, not initial setup.

## Features

- Connect multiple calendar sources (CalDAV, iCal)
- Aggregate events into one main calendar, with configurable per-source sync rules (rename, exclude, shift time)
- Organize calendars using profiles
- Automatic syncing on a configurable interval, plus a public `.ics` subscribe feed per profile
- Smart scheduling: create tasks that will be scheduled and synced in your calendar

## Documentation

The documentation is available in the [docs](docs) directory. It provides comprehensive guides for installation, administration, development and usage.

- [Admin Guide](docs/admin.md) – Detailed instructions for setting up and managing Chronicle
- [Developer Guide](docs/dev.md) – Guidance for contributing to and extending Chronicle
- [User Guide](docs/user.md) – Step-by-step instructions for using Chronicle effectively

## Versioning

This project uses [Semantic Versioning](https://semver.org/).

## Contributing

Contributions are currently not accepted.

This projects documents architectural decisions via ADRs. You can find them in the [docs/architecture/decisions](docs/architecture/decisions) directory.

This project uses [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) for commit messages.

## License

This project is licensed under the GPL-3.0 License. See the [LICENSE](LICENSE) file for details.
